import json
import re
from pathlib import Path
from typing import Any, Dict, Iterator

import pytest

from strictdoc.features.dependencies.dependency_file import Dependency
from strictdoc.features.dependencies.update_state import EditionUpdate
from strictdoc.features.desktop.catalog_cache import CatalogReading
from strictdoc.features.desktop.home_app import (
    TEMPLATES,
    build_catalog_tree,
    render_home,
    set_language_from_environment,
)
from strictdoc.features.desktop.home_dashboard import (
    DashboardProject,
    DashboardRow,
    DependencyNews,
    LatestEdition,
    OpenComments,
)
from strictdoc.features.desktop.settings import DesktopSettings
from strictdoc.features.i18n import i18n
from strictdoc.features.project_catalog.catalog import (
    CatalogProject,
    CatalogRole,
)

CATALOG = [
    {
        "identifier": "demo/isis",
        "title": "ISIS",
        "display_path": "Satellites/ISIS",
        "description": "Instrument de bord",
        "clone_url": "file:///unused/isis.git",
        "role": "administrator",
    },
    {
        "identifier": "demo/ariane",
        "title": "Ariane",
        "display_path": "Lanceurs/Ariane",
        "description": "",
        "clone_url": "file:///unused/ariane.git",
        "role": "reader",
    },
]


def _create_project(display_path: str, title: str) -> CatalogProject:
    return CatalogProject(
        identifier=display_path,
        title=title,
        display_path=display_path,
        description="",
        clone_url="file:///unused.git",
        role=CatalogRole.READER,
    )


@pytest.fixture(name="catalog_path")
def fixture_catalog_path(tmp_path: Path) -> str:
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(CATALOG), encoding="utf-8")
    return str(path)


@pytest.fixture(name="restore_language", autouse=True)
def fixture_restore_language() -> Iterator[None]:
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


def test_001_projects_are_grouped_by_the_folders_of_their_path() -> None:
    root = build_catalog_tree(
        [
            _create_project("Satellites/ISIS", "ISIS"),
            _create_project("Satellites/Orion/Payload", "Payload"),
            _create_project("Lanceurs/Ariane", "Ariane"),
            _create_project("Tools", "Tools"),
            _create_project("Satellites/Pleiades", "Pleiades"),
        ]
    )

    assert [folder_.name for folder_ in root.folders] == [
        "Lanceurs",
        "Satellites",
    ]
    assert [project_.title for project_ in root.projects] == ["Tools"]
    satellites = root.folders[1]
    assert [folder_.name for folder_ in satellites.folders] == ["Orion"]
    assert [project_.title for project_ in satellites.projects] == [
        "ISIS",
        "Pleiades",
    ]
    assert [project_.title for project_ in satellites.folders[0].projects] == [
        "Payload"
    ]


def test_002_empty_catalog_gives_an_empty_tree() -> None:
    root = build_catalog_tree([])

    assert root.folders == []
    assert root.projects == []


def test_003_page_of_the_first_launch(catalog_path: str) -> None:
    settings = DesktopSettings(
        catalog_provider="fake", fake_catalog_path=catalog_path
    )

    page = render_home(settings).body.decode("utf-8")

    assert 'data-testid="home-welcome"' in page
    assert page.count('data-testid="catalog-project"') == 2
    assert page.count('data-testid="catalog-folder"') == 2
    assert 'lang="en"' in page


def test_004_no_welcome_message_once_a_project_was_opened(
    catalog_path: str,
) -> None:
    settings = DesktopSettings(
        catalog_provider="fake",
        fake_catalog_path=catalog_path,
        project_folders={"demo/isis": "/data/isis"},
    )

    page = render_home(settings).body.decode("utf-8")

    assert 'data-testid="home-welcome"' not in page
    assert 'data-testid="catalog-project"' in page


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        (
            DesktopSettings(catalog_provider="ldap"),
            "Unknown catalog provider",
        ),
        (
            DesktopSettings(
                catalog_provider="fake", fake_catalog_path="/missing.json"
            ),
            "/missing.json",
        ),
        (DesktopSettings(catalog_provider="fake"), "fake_catalog_path"),
    ],
)
def test_005_catalog_error_is_a_message_in_the_page(
    settings: DesktopSettings, message: str
) -> None:
    page = render_home(settings).body.decode("utf-8")

    assert 'data-testid="catalog-error"' in page
    assert message in page
    assert "Traceback" not in page
    assert 'data-testid="catalog-search"' not in page


def test_006_page_is_in_french_when_the_language_is_french(
    catalog_path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("STRICTDOC_LANGUAGE", "fr")
    set_language_from_environment()
    settings = DesktopSettings(
        catalog_provider="fake", fake_catalog_path=catalog_path
    )

    page = render_home(settings).body.decode("utf-8")

    assert 'lang="fr"' in page
    assert "Bienvenue dans StrictDoc" in page
    assert "administrateur" in page
    assert "Rechercher un projet par nom" in page


def test_007_language_is_english_without_the_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("STRICTDOC_LANGUAGE", raising=False)
    i18n.set_language("fr")

    set_language_from_environment()

    assert i18n.get_language() == "en"


def test_008_unknown_language_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STRICTDOC_LANGUAGE", "de")

    with pytest.raises(ValueError, match="expected one of"):
        set_language_from_environment()


def test_009_a_project_with_changes_not_sent_has_a_mark(
    catalog_path: str,
) -> None:
    settings = DesktopSettings(
        catalog_provider="fake",
        fake_catalog_path=catalog_path,
        project_folders={"demo/isis": "/data/isis"},
    )

    without_mark = render_home(settings).body.decode("utf-8")
    page = render_home(
        settings,
        unsent_messages={
            "demo/isis": "Waiting for the network to share your changes."
        },
    ).body.decode("utf-8")

    assert 'data-testid="catalog-project-unsent"' not in without_mark
    assert page.count('data-testid="catalog-project-unsent"') == 1
    assert "Waiting for the network to share your changes." in page
    assert "changes not sent" in page


def test_010_the_mark_is_in_french_when_the_language_is_french(
    catalog_path: str,
) -> None:
    settings = DesktopSettings(
        catalog_provider="fake", fake_catalog_path=catalog_path
    )
    i18n.set_language("fr")

    page = render_home(
        settings, unsent_messages={"demo/isis": "Sign in to share"}
    ).body.decode("utf-8")

    assert "modifications non envoyées" in page


def test_011_projects_that_the_catalog_does_not_list_are_shown_apart(
    catalog_path: str,
) -> None:
    settings = DesktopSettings(
        catalog_provider="fake",
        fake_catalog_path=catalog_path,
        project_folders={
            "demo/isis": "/data/isis",
            "demo/removed": "/data/removed",
        },
    )

    page = render_home(
        settings, running_identifiers={"demo/removed"}
    ).body.decode("utf-8")
    listed_part = page.split('data-testid="computer-projects"')[0]
    other_part = page.split('data-testid="computer-projects"')[1]

    assert page.count('data-testid="computer-project"') == 1
    assert "demo/removed" in other_part
    assert "Folder: /data/removed" in other_part
    assert "Forget" in other_part
    assert 'data-testid="catalog-project-close"' in other_part
    assert 'data-testid="catalog-project-change-folder"' not in other_part
    assert "Folder: /data/isis" in listed_part
    assert "demo/isis" not in other_part


def test_012_no_list_apart_when_the_catalog_is_not_read(
    catalog_path: str,
) -> None:
    folders = {"demo/removed": "/data/removed"}
    settings = DesktopSettings(
        catalog_provider="fake",
        fake_catalog_path="/missing.json",
        project_folders=folders,
    )
    read_settings = DesktopSettings(
        catalog_provider="fake",
        fake_catalog_path=catalog_path,
        project_folders=folders,
    )

    with_error = render_home(settings).body.decode("utf-8")
    with_sign_in = render_home(
        settings,
        catalog_reading=CatalogReading([], is_sign_in_required=True),
    ).body.decode("utf-8")
    with_catalog = render_home(read_settings).body.decode("utf-8")

    assert 'data-testid="catalog-error"' in with_error
    assert 'data-testid="computer-projects"' not in with_error
    assert 'data-testid="computer-projects"' not in with_sign_in
    # The same folders give the list once the catalog is read.
    assert 'data-testid="computer-projects"' in with_catalog
    assert "Folder: /data/removed" in with_catalog


def test_012b_list_apart_follows_the_last_known_catalog_when_offline(
    catalog_path: str,
) -> None:
    settings = DesktopSettings(
        catalog_provider="fake",
        fake_catalog_path=catalog_path,
        project_folders={
            "demo/isis": "/data/isis",
            "demo/removed": "/data/removed",
        },
    )
    last_known = CatalogReading(
        [_create_project("demo/isis", "ISIS")],
        is_last_known=True,
        saved_at=1_700_000_000.0,
    )

    page = render_home(settings, catalog_reading=last_known).body.decode(
        "utf-8"
    )
    other_part = page.split('data-testid="computer-projects"')[1]

    assert 'data-testid="catalog-last-known"' in page
    assert page.count('data-testid="computer-project"') == 1
    assert "Folder: /data/removed" in other_part
    assert "/data/isis" not in other_part


def test_013_list_apart_is_in_french(catalog_path: str) -> None:
    settings = DesktopSettings(
        catalog_provider="fake",
        fake_catalog_path=catalog_path,
        project_folders={"demo/removed": "/data/removed"},
    )
    i18n.set_language("fr")

    page = render_home(settings).body.decode("utf-8")

    assert "Projets de cet ordinateur absents du catalogue" in page
    assert "Dossier : /data/removed" in page
    assert "Oublier" in page


def _create_row(
    title: str = "Alpha", folder: str = "/data/alpha", **values: Any
) -> DashboardRow:
    project = DashboardProject("demo/alpha", title, folder, False)
    defaults: Dict[str, Any] = {
        "is_folder_present": True,
        "unsent_count": 0,
        "unsent_text": "",
        "is_choice_waiting": False,
        "latest_edition": None,
        "is_edition_known": True,
        "dependencies": DependencyNews((), ()),
        "open_comments": OpenComments(0, True),
    }
    defaults.update(values)
    return DashboardRow(project=project, **defaults)


def _render_dashboard(*rows: DashboardRow) -> str:
    return TEMPLATES.get_template("home_dashboard.jinja.html").render(
        rows=list(rows)
    )


def test_014_the_home_has_the_summary_when_a_folder_is_kept(
    catalog_path: str,
) -> None:
    settings = DesktopSettings(
        catalog_provider="fake",
        fake_catalog_path=catalog_path,
        project_folders={"demo/isis": "/data/isis"},
    )

    page = render_home(settings, has_dashboard=True).body.decode("utf-8")

    assert 'data-testid="dashboard"' in page
    assert 'data-url="/dashboard"' in page
    assert "Your projects on this computer" in page
    # The page holds the wait only: the summary comes after, from /dashboard.
    assert 'data-testid="dashboard-loading"' in page
    assert 'data-testid="dashboard-table"' not in page
    assert page.index('data-testid="dashboard"') < page.index(
        'data-testid="catalog"'
    )


def test_015_the_home_has_no_summary_without_a_kept_folder(
    catalog_path: str,
) -> None:
    settings = DesktopSettings(
        catalog_provider="fake", fake_catalog_path=catalog_path
    )

    page = render_home(settings).body.decode("utf-8")

    assert 'data-testid="dashboard"' not in page
    assert "Your projects on this computer" not in page


def test_016_the_summary_escapes_the_values_and_links_each_case() -> None:
    dependency = Dependency("SYS", "Satellites/SYS", "SYS-SPEC", "B")
    rows = [
        _create_row(
            title="<script>alert(1)</script>",
            unsent_count=2,
            unsent_text="Sign in to share your changes.",
            is_choice_waiting=True,
            latest_edition=LatestEdition(
                "DOC/B", "2026-03-01", False, ("OTHER/A",)
            ),
            dependencies=DependencyNews((EditionUpdate(dependency, "C"),), ()),
            open_comments=OpenComments(1, True),
        ),
        _create_row(
            title="Beta",
            dependencies=DependencyNews((), ("<script>bad()</script>",)),
        ),
        _create_row(
            title="Gamma",
            folder="/data/<script>gone()</script>",
            is_folder_present=False,
        ),
    ]

    page = _render_dashboard(*rows)

    assert "<script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "&lt;script&gt;bad()&lt;/script&gt;" in page
    assert "Folder not found: /data/&lt;script&gt;gone()&lt;/script&gt;" in page
    pages = re.findall(r'name="page" value="([^"]*)"', page)
    # The changes and the choice and the dependency open the home of the
    # project, the edition the comparison, the comments the comments.
    assert pages == ["", "", "versions", "", "comments", ""]
    assert 'data-next-edition="C"' in page
    assert "2 changes not sent" in page
    assert "DOC/B of 2026-03-01" in page
    assert "1 open comment" in page
    assert "Latest editions: OTHER/A" in page
    assert "Choose which version to keep" in page


def test_017_the_summary_is_in_french(catalog_path: str) -> None:
    dependency = Dependency("SYS", "Satellites/SYS", "SYS-SPEC", "B")
    i18n.set_language("fr")
    row = _create_row(
        unsent_count=1,
        is_choice_waiting=True,
        latest_edition=LatestEdition("DOC/B", "2026-03-01", False, ()),
        dependencies=DependencyNews((EditionUpdate(dependency, "C"),), ()),
        open_comments=OpenComments(3, False),
    )
    settings = DesktopSettings(
        catalog_provider="fake",
        fake_catalog_path=catalog_path,
        project_folders={"demo/isis": "/data/isis"},
    )

    page = _render_dashboard(row)
    home = render_home(settings, has_dashboard=True).body.decode("utf-8")

    assert "Vos projets sur cet ordinateur" in home
    assert "Lecture de l'état de vos projets." in home
    assert "L'état de vos projets ne peut pas être affiché." in home
    assert "1 modification non envoyée" in page
    assert "Choisir la version à garder" in page
    assert "DOC/B du 2026-03-01" in page
    assert "Nouvelle édition C de SYS-SPEC (dépendance SYS)" in page
    assert "3 commentaires ouverts" in page
    assert "Certains fichiers n'ont pas pu être lus." in page
    for text_ in ("Modifications non envoyées", "Choix en attente"):
        assert text_ in page


def test_018_unknown_values_are_said() -> None:
    row = _create_row(
        is_unsent_known=False,
        is_choice_waiting=None,
        is_edition_known=False,
        dependencies=None,
        open_comments=None,
    )

    page = _render_dashboard(row)
    i18n.set_language("fr")
    french_page = _render_dashboard(row)

    assert page.count('data-state="unknown"') == 5
    assert page.count("Unknown") == 5
    assert "This information cannot be read." in page
    assert 'data-testid="dashboard-open"' not in page
    assert french_page.count("Inconnu") == 5
    assert "Cette information ne peut pas être lue." in french_page
