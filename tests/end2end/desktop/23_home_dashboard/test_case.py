"""
The summary of the projects on the home screen of the desktop application.

Three projects of the catalog have a folder on the computer, and the
application starts none of them: Alpha has a change that is not sent, two
editions of a document and an open comment, Beta waits for a choice between
two versions, Gamma has a new edition of a dependency in the cache of the
project. The home screen shows one row for each, and each cell opens the
project at the page that suits it. No server of GitLab, real or fake, is
involved: nobody is signed in.
"""

import json
import os
import shutil
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Dict, Iterator, Optional
from unittest import mock
from urllib.parse import urlsplit

import pytest
from git import Actor, Repo

from strictdoc.features.comments.model import Comment, format_comment
from strictdoc.features.dependencies.dependency_file import (
    DEPENDENCIES_FILE_NAME,
    Dependency,
)
from strictdoc.features.dependencies.locations import (
    CURRENT_FILE_NAME,
    get_dependency_cache_root,
    get_edition_path,
)
from strictdoc.features.dependencies.update_state import (
    EditionUpdate,
    get_edition_updates_path,
    write_edition_updates,
)
from strictdoc.features.desktop.paths import get_project_output_dir
from strictdoc.features.desktop.settings import DesktopSettings, save_settings
from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_projects import (
    add_document_to_remote,
    create_remote,
    write_catalog,
)
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.end2end_test_setup import End2EndTestSetup

ACTOR = Actor("Test", "test@example.org")
COMMENT_TEXT = "Please check the braking distance."
WAIT_SECONDS = 40.0
UPSTREAM = Dependency("SYS", "Satellites/SYS", "SYS-SPEC", "B")
EDITION_COMMIT = "a" * 40

TABLE = '[data-testid="dashboard-table"]'
OPENED_MARK = '[data-testid="catalog-project-opened"]'
OPEN_BUTTON = '[data-testid="dashboard-open"]'


def _row(identifier: str) -> str:
    return f'[data-testid="dashboard-row"][data-identifier="{identifier}"]'


def _cell(identifier: str, name: str) -> str:
    return f'{_row(identifier)} [data-testid="dashboard-{name}"]'


def _write_comment(identifier: str, status: str, body: str) -> str:
    comment = Comment(
        body=body,
        id=identifier,
        author="anna",
        date="2026-01-01T00:00:00Z",
        status=status,
    )
    return f"COMMENT: >>>\n{format_comment(comment)}\n<<<\n"


def _commit_all(repo: Repo, message: str) -> str:
    repo.git.add("-A")
    commit = repo.index.commit(message, author=ACTOR, committer=ACTOR)
    return str(commit.hexsha)


def _create_alpha_remote(root: str) -> str:
    """
    A project with a document of UID DOC-ALPHA, one open and one resolved
    comment, and the editions A1 then A of the document.
    """
    work_path = os.path.join(root, "alpha_work")
    os.makedirs(work_path)
    Path(work_path, "strictdoc.toml").write_text(
        '[project]\nfeatures = ["COMMENTS"]\n', encoding="utf-8"
    )
    Path(work_path, "doc.sdoc").write_text(
        "[DOCUMENT]\n"
        "TITLE: Document Alpha\n"
        "UID: DOC-ALPHA\n"
        "\n"
        "[REQUIREMENT]\n"
        "UID: REQ-1\n"
        "TITLE: Braking\n"
        "STATEMENT: The system shall brake.\n"
        + _write_comment("c1", "open", COMMENT_TEXT)
        + _write_comment("c2", "resolved", "This one is done.")
        + "\n",
        encoding="utf-8",
    )
    repo = Repo.init(work_path, initial_branch="main")
    first = _commit_all(repo, "Add the document")
    repo.create_tag("DOC-ALPHA/A1", ref=first)
    Path(work_path, "notes.txt").write_text("second", encoding="utf-8")
    second = _commit_all(repo, "Second state")
    repo.create_tag("DOC-ALPHA/A", ref=second)
    repo.close()
    bare_path = os.path.join(root, "alpha.git")
    Repo.clone_from(work_path, bare_path, bare=True).close()
    return f"file://{bare_path}"


def _create_gamma_remote(root: str) -> str:
    """A project that follows the edition B of a document of another one."""
    remote_url = create_remote(root, "gamma", "Document Gamma")
    work_path = os.path.join(root, "gamma_dependencies")
    repo = Repo.clone_from(remote_url, work_path)
    Path(work_path, DEPENDENCIES_FILE_NAME).write_text(
        json.dumps(
            {
                "version": 1,
                "dependencies": [
                    {
                        "alias": UPSTREAM.alias,
                        "project": UPSTREAM.project,
                        "document": UPSTREAM.document,
                        "edition": UPSTREAM.edition,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    _commit_all(repo, "Follow the upstream project")
    repo.remotes.origin.push()
    repo.close()
    return remote_url


class Projects:
    """The three projects: their remotes, their folders and the settings."""

    def __init__(self, root: str) -> None:
        self.root: str = root
        self.user_path: str = os.path.join(root, "user")
        self.catalog_path: str = os.path.join(root, "catalog.json")
        self.remote_urls: Dict[str, str] = {
            "Alpha": _create_alpha_remote(root),
            "Beta": create_remote(root, "beta", "Document Beta"),
            "Gamma": _create_gamma_remote(root),
        }
        self.folders: Dict[str, str] = {
            name_: os.path.join(root, f"folder_{name_}")
            for name_ in self.remote_urls
        }
        roles = {"Alpha": "author", "Beta": "reader", "Gamma": "author"}
        write_catalog(
            self.catalog_path,
            [
                {
                    "identifier": f"demo/{name_.lower()}",
                    "title": name_,
                    "display_path": f"Satellites/{name_}",
                    "clone_url": self.remote_urls[name_],
                    "role": roles[name_],
                }
                for name_ in self.remote_urls
            ],
        )
        for name_, folder_ in self.folders.items():
            Repo.clone_from(self.remote_urls[name_], folder_).close()
        self._create_unsent_change()
        self._create_waiting_choice(root)
        self._create_new_edition()
        self._write_settings()

    def get_cache_root(self, name: str) -> str:
        with mock.patch.dict(
            os.environ,
            {"XDG_CACHE_HOME": os.path.join(self.user_path, "cache")},
        ):
            return get_dependency_cache_root(
                str(get_project_output_dir(self.folders[name]))
            )

    def _create_unsent_change(self) -> None:
        # Nobody is signed in: the commit stays in the folder of Alpha.
        repo = Repo(self.folders["Alpha"])
        Path(self.folders["Alpha"], "local.sdoc").write_text(
            "[DOCUMENT]\nTITLE: Local\n", encoding="utf-8"
        )
        _commit_all(repo, "Add a local document")
        repo.close()

    def _create_waiting_choice(self, root: str) -> None:
        add_document_to_remote(
            self.remote_urls["Beta"],
            os.path.join(root, "beta_colleague"),
            "colleague.sdoc",
            "Colleague",
        )
        repo = Repo(self.folders["Beta"])
        Path(self.folders["Beta"], "mine.sdoc").write_text(
            "[DOCUMENT]\nTITLE: Mine\n", encoding="utf-8"
        )
        _commit_all(repo, "Add my document")
        repo.git.update_environment(
            GIT_COMMITTER_NAME=ACTOR.name, GIT_COMMITTER_EMAIL=ACTOR.email
        )
        repo.git.fetch("origin")
        branch = repo.active_branch.name
        repo.git.merge("--no-commit", "--no-ff", f"origin/{branch}")
        repo.close()

    def _create_new_edition(self) -> None:
        cache_root = self.get_cache_root("Gamma")
        write_edition_updates(cache_root, [EditionUpdate(UPSTREAM, "C")])
        edition_path = Path(
            get_edition_path(cache_root, replace(UPSTREAM, edition="C"))
        )
        (edition_path / EDITION_COMMIT).mkdir(parents=True)
        (edition_path / CURRENT_FILE_NAME).write_text(
            EDITION_COMMIT, encoding="utf-8"
        )

    def _write_settings(self) -> None:
        settings_path = Path(
            self.user_path, "config", "StrictDoc", "settings.json"
        )
        settings_path.parent.mkdir(parents=True)
        save_settings(
            DesktopSettings(
                catalog_provider="fake",
                fake_catalog_path=self.catalog_path,
                project_folders={
                    f"demo/{name_.lower()}": folder_
                    for name_, folder_ in self.folders.items()
                },
            ),
            path=settings_path,
        )


@dataclass(frozen=True)
class Home:
    projects: Projects
    # The home screen, for a browser that has the session cookie.
    url: str


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    def test_001_the_summary_shows_the_closed_projects_without_starting_them(
        self,
    ) -> None:
        with self._open_home():
            self._wait_for_cell(
                f'{_cell("demo/alpha", "unsent")}[data-count="1"]'
            )

            assert (
                self.get_attribute(
                    _cell("demo/alpha", "edition"), "data-edition"
                )
                == "DOC-ALPHA/A"
            )
            assert (
                self.get_attribute(
                    _cell("demo/alpha", "comments"), "data-count"
                )
                == "1"
            )
            self.assert_element(
                f'{_cell("demo/beta", "choice")}[data-waiting="true"]'
            )
            self.assert_element(
                f'{_cell("demo/gamma", "dependency")} [data-next-edition="C"]'
            )
            assert (
                self.get_attribute(_cell("demo/gamma", "unsent"), "data-count")
                == "0"
            )
            # No project was started by the summary.
            assert not self.is_element_present(OPENED_MARK)
            assert not self.is_element_present(
                '[data-testid="dashboard-opened"]'
            )

    def test_002_each_case_opens_the_project_at_its_page(self) -> None:
        with self._open_home() as home:
            self._wait_for_cell(_cell("demo/alpha", "comments"))

            self.click(f"{_cell('demo/alpha', 'comments')} {OPEN_BUTTON}")

            self.wait_for_text(COMMENT_TEXT, timeout=WAIT_SECONDS)
            assert urlsplit(self.get_current_url()).path == "/comments"

            # The server of Alpha is started and has given its cookie.
            self.open(home.url)
            self.wait_for_element_present(TABLE, timeout=WAIT_SECONDS)
            self.click(f"{_cell('demo/alpha', 'edition')} {OPEN_BUTTON}")

            self.wait_for_element_present(
                '[data-testid="desktop-indicator"]', timeout=WAIT_SECONDS
            )
            assert urlsplit(self.get_current_url()).path == "/diff"

    def test_003_a_value_that_cannot_be_read_leaves_the_rest(self) -> None:
        with self._open_home(is_launched=False) as home:
            projects = home.projects
            shutil.rmtree(projects.folders["Beta"])
            edition_updates = get_edition_updates_path(
                projects.get_cache_root("Gamma")
            )
            Path(edition_updates).write_text("{abîmé", encoding="utf-8")
            Path(projects.folders["Alpha"], DEPENDENCIES_FILE_NAME).write_text(
                "this is not JSON", encoding="utf-8"
            )

            self._launch(home.url)

            self._wait_for_cell('[data-testid="dashboard-folder-missing"]')
            assert self.is_element_present(
                f'{_row("demo/beta")} [data-testid="dashboard-folder-missing"]'
            )
            assert not self.is_element_present(
                f"{_cell('demo/gamma', 'dependency')} [data-next-edition]"
            )
            self.assert_element(
                f'{_cell("demo/gamma", "comments")}[data-count="0"]'
            )
            # The errors are in a closed list: present, not visible.
            self.wait_for_element_present(
                f"{_cell('demo/alpha', 'dependency')} "
                '[data-testid="dashboard-dependency-errors"]'
            )
            assert (
                self.get_attribute(
                    _cell("demo/alpha", "comments"), "data-count"
                )
                == "1"
            )

    def test_004_the_summary_is_in_french(self) -> None:
        with self._open_home(language="fr"):
            self._wait_for_cell(_cell("demo/alpha", "comments"))

            self.assert_text("Vos projets sur cet ordinateur")
            self.assert_text(
                "1 commentaire ouvert", _cell("demo/alpha", "comments")
            )

    @contextmanager
    def _open_home(
        self, language: Optional[str] = None, is_launched: bool = True
    ) -> Iterator[Home]:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        with tempfile.TemporaryDirectory() as root:
            projects = Projects(root)
            with DesktopTestServer(
                input_path=test_setup.path_to_sandbox,
                fake_catalog_path=projects.catalog_path,
                user_path=projects.user_path,
                language=language,
            ) as test_server:
                self.open(test_server.get_start_url())
                home = Home(projects, test_server.get_home_url())
                if is_launched:
                    self._launch(home.url)
                yield home

    def _launch(self, home_url: str) -> None:
        self.open(home_url)
        self.wait_for_element_present(TABLE, timeout=WAIT_SECONDS)

    def _wait_for_cell(self, selector: str) -> None:
        """
        Reload the home screen until the cell is there: the queue that sends
        the changes counts them once it has passed over the folders.
        """
        deadline = time.monotonic() + WAIT_SECONDS
        while True:
            if self.is_element_present(selector):
                return
            assert time.monotonic() < deadline, selector
            time.sleep(0.3)
            self.refresh_page()
            self.wait_for_element_present(TABLE, timeout=WAIT_SECONDS)
