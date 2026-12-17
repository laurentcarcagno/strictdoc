"""
The source of the screen of the dependencies: the server and the root of the
projects, the projects that the user may choose from, and the path of the
project itself. The web reads the Git configuration, the desktop reads its
settings and its last known catalog.
"""

import logging
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

import pytest
from starlette.applications import Starlette
from starlette.datastructures import State

from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.dependencies.desktop_fetch import (
    DesktopMirrorBackend,
    create_desktop_source,
)
from strictdoc.features.dependencies.edition_fetch import WebMirrorBackend
from strictdoc.features.dependencies.upstream_source import (
    SOURCE_STATE_NAME,
    UpstreamSource,
    create_web_source,
    find_own_project,
    get_upstream_source,
    read_origin_url,
)
from strictdoc.features.desktop.catalog_cache import (
    CachedCatalog,
    CatalogCache,
)
from strictdoc.features.desktop.git_access import (
    DesktopGitService,
    GitAccess,
)
from strictdoc.features.desktop.local_server import give_dependency_source
from strictdoc.features.desktop.settings import (
    DesktopSettings,
    save_settings,
)
from strictdoc.features.git_config.committer import GitCommitter
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.git_config.git_service import Author, GitService
from strictdoc.features.project_catalog.catalog import (
    CatalogProject,
    CatalogRole,
)
from strictdoc.features.roles.principal import Principal

SERVER = "https://gitlab.example.org"
ORIGIN = "https://user:secret@gitlab.example.org/grp/Sat/ISIS.git"


def _create_repository(path: Path, origin: Optional[str]) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    if origin is not None:
        subprocess.run(
            ["git", "-C", str(path), "remote", "add", "origin", origin],
            check=True,
        )
    return path


def _create_config(base: Path, git: Optional[GitConfig]) -> ProjectConfig:
    config = ProjectConfig.default_config()
    config.output_dir = str(base / "output")
    config.git = git
    return config


def _create_committer(root: Path) -> GitCommitter:
    return GitCommitter(
        GitService(str(root)), lambda: Author("Test", "test@example.org")
    )


def _create_project(identifier: str, display_path: str) -> CatalogProject:
    return CatalogProject(
        identifier=identifier,
        title=display_path,
        display_path=display_path,
        description="",
        clone_url="",
        role=CatalogRole.READER,
    )


def _save_catalog(
    path: Path, gitlab_url: str, projects_root: str, *paths: str
) -> CatalogCache:
    cache = CatalogCache(path)
    cache.save(
        CachedCatalog(
            gitlab_url=gitlab_url,
            projects_root=projects_root,
            username="user",
            display_name="User",
            email="user@example.org",
            saved_at=1.0,
            projects=tuple(
                _create_project(str(number_), path_)
                for number_, path_ in enumerate(paths, start=1)
            ),
        )
    )
    return cache


def test_721_the_web_source_uses_the_git_configuration(tmp_path: Path) -> None:
    root = _create_repository(tmp_path / "project", ORIGIN)
    git_config = GitConfig(
        gitlab_url=SERVER, group_path="grp", token_env="DEP_TOKEN"
    )

    source = create_web_source(
        _create_config(tmp_path, git_config), _create_committer(root)
    )

    assert isinstance(source.backend, WebMirrorBackend)
    assert source.server_url == SERVER
    assert source.projects_root == "grp"
    assert source.own_project == "Sat/ISIS"
    assert source.known_projects is None
    assert source.cache_root.endswith("_cache")
    assert source.get_url("Sat/SYS") == f"{SERVER}/grp/Sat/SYS.git"
    assert source.get_url("a/../b") is None

    without_git = create_web_source(_create_config(tmp_path, None), None)

    assert without_git.server_url == ""
    assert without_git.projects_root == ""
    assert without_git.own_project is None
    assert without_git.known_projects is None
    assert without_git.get_url("Sat/SYS") is None
    no_origin = create_web_source(
        _create_config(tmp_path, git_config),
        _create_committer(_create_repository(tmp_path / "other", None)),
    )
    assert no_origin.own_project is None


def test_722_the_desktop_source_lists_the_catalog_but_its_own_project(
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    settings_path = tmp_path / "settings.json"
    save_settings(
        DesktopSettings(
            gitlab_url=SERVER,
            gitlab_projects_root="grp",
            project_folders={"1": str(project_root)},
        ),
        settings_path,
    )
    paths = ("Sat/ISIS", "Sat/SYS", "other/Zed", "Sat/Alpha")

    def create(
        catalog_cache: CatalogCache, origin: Optional[str] = None
    ) -> UpstreamSource:
        return create_desktop_source(
            str(project_root),
            str(tmp_path / "cache"),
            GitAccess(),
            origin,
            settings_path=settings_path,
            catalog_cache=catalog_cache,
        )

    source = create(_save_catalog(tmp_path / "c1.json", SERVER, "grp", *paths))

    assert isinstance(source.backend, DesktopMirrorBackend)
    assert source.server_url == SERVER
    assert source.projects_root == "grp"
    assert source.own_project == "Sat/ISIS"
    assert source.known_projects == ("other/Zed", "Sat/Alpha", "Sat/SYS")
    assert source.get_url("Sat/SYS") == f"{SERVER}/grp/Sat/SYS.git"
    slash = create(
        _save_catalog(tmp_path / "c2.json", SERVER + "/", "/grp/", *paths)
    )
    assert slash.known_projects == source.known_projects
    other_server = create(
        _save_catalog(
            tmp_path / "c3.json", "https://other.example.org", "grp", *paths
        ),
        ORIGIN,
    )
    assert other_server.known_projects is None
    assert other_server.own_project == "Sat/ISIS"
    other_root = create(
        _save_catalog(tmp_path / "c4.json", SERVER, "elsewhere", *paths)
    )
    assert other_root.known_projects is None
    assert other_root.own_project is None
    missing = create(CatalogCache(tmp_path / "none.json"))
    assert missing.known_projects is None


@pytest.mark.parametrize(
    ("origin", "server", "root", "expected"),
    [
        (ORIGIN, SERVER, "grp", "Sat/ISIS"),
        (ORIGIN, SERVER + "/", "/grp/", "Sat/ISIS"),
        (
            "HTTPS://u:s@GITLAB.EXAMPLE.ORG/GRP/SAT/ISIS.GIT",
            SERVER,
            "grp",
            "SAT/ISIS",
        ),
        (
            "https://gitlab.example.org/GRP/sat/isis.GIT/",
            SERVER,
            "grp",
            "sat/isis",
        ),
        (
            "https://gitlab.example.org:8443/grp/Sat/ISIS.git",
            SERVER,
            "grp",
            None,
        ),
        (
            "https://gitlab.example.org:8443/grp/Sat/ISIS.git",
            SERVER + ":8443",
            "grp",
            "Sat/ISIS",
        ),
        ("file:///srv/git/grp/Sat/ISIS.git", SERVER, "grp", None),
        ("git@gitlab.example.org:grp/Sat/ISIS.git", SERVER, "grp", None),
        ("https://other.example.org/grp/Sat/ISIS.git", SERVER, "grp", None),
        ("https://gitlab.example.org/other/Sat/ISIS.git", SERVER, "grp", None),
        ("https://gitlab.example.org/grp/ISIS.git", SERVER, "grp2", None),
        ("https://gitlab.example.org/grp/admins/ISIS.git", SERVER, "grp", None),
        ("https://gitlab.example.org/grp/", SERVER, "grp", None),
        ("http://gitlab.example.org/grp/Sat/ISIS.git", SERVER, "grp", None),
        ("", SERVER, "grp", None),
        (None, SERVER, "grp", None),
        (ORIGIN, "", "grp", None),
    ],
)
def test_723_the_own_project_comes_from_the_origin_address(
    origin: Optional[str],
    server: str,
    root: str,
    expected: Optional[str],
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)

    assert find_own_project(origin, server, root) == expected

    assert "secret" not in caplog.text
    assert "secret" not in capsys.readouterr().out


def test_723_the_origin_address_is_read_and_never_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    root = _create_repository(tmp_path / "project", ORIGIN)

    assert read_origin_url(_create_committer(root)) == ORIGIN
    assert read_origin_url(None) is None
    assert (
        read_origin_url(
            _create_committer(_create_repository(tmp_path / "x", None))
        )
        is None
    )
    broken = _create_committer(root)
    broken.service.project_root = str(tmp_path / "nowhere")
    assert read_origin_url(broken) is None
    assert "secret" not in caplog.text


def test_724_a_desktop_project_without_a_source_never_uses_the_web(
    tmp_path: Path,
) -> None:
    config = _create_config(
        tmp_path, GitConfig(gitlab_url=SERVER, token_env="DEP_TOKEN")
    )
    request = SimpleNamespace(app=SimpleNamespace(state=State()))
    config.enable_desktop_mode(
        lambda: Principal(
            user="a", subject="a", email="a@example.org", role="administrator"
        )
    )

    assert get_upstream_source(request, config, None) is None

    config.auth_mode = "none"
    web = get_upstream_source(request, config, None)
    assert web is not None
    assert isinstance(web.backend, WebMirrorBackend)
    given = create_web_source(_create_config(tmp_path, None), None)
    setattr(request.app.state, SOURCE_STATE_NAME, lambda: given)
    assert get_upstream_source(request, config, None) is given
    setattr(request.app.state, SOURCE_STATE_NAME, lambda: None)
    assert get_upstream_source(request, config, None) is None


def test_725_the_desktop_application_gives_its_source(tmp_path: Path) -> None:
    root = _create_repository(tmp_path / "project", ORIGIN)
    config = _create_config(tmp_path, None)
    application = Starlette()
    context = SimpleNamespace(git_committer=None)
    application.state.project_context = context
    access = GitAccess()

    give_dependency_source(application, config, access)

    provider = getattr(application.state, SOURCE_STATE_NAME)
    assert provider() is None
    context.git_committer = _create_committer(root)
    assert provider() is None
    desktop_committer = GitCommitter(
        DesktopGitService(str(root), access),
        lambda: Author("Test", "test@example.org"),
    )
    context.git_committer = desktop_committer

    source = provider()

    assert source is not None
    assert isinstance(source.backend, DesktopMirrorBackend)
    assert source.cache_root.endswith("_cache")
    assert source.cache_root.startswith(str(tmp_path / "output"))
    # The settings of the computer of the test have no server.
    assert source.get_url("Sat/SYS") is None
    again = provider()
    assert again is not None and again is not source
