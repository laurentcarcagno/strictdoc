"""
The screen of the dependencies in the desktop application.

The administrator of a project adds a dependency on a document of another
project of the catalog: they choose the project, name the document, pick the
edition, and the application brings it to the computer and writes the file of
the dependencies. They remove it after a warning about the relations that stay.
Each change goes to the server of the project. An author has no access.

The upstream project is a bare repository that the fake GitLab serves over
HTTP, to read, to the signed-in user only.
"""

import os
import re
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, Tuple

import pytest
from git import Actor, Repo

from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.desktop.fake_gitlab import (
    CLIENT_ID,
    DEVELOPER,
    GROUP_PATH,
    OTHER_GROUPS,
    FakeGitLab,
)
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.components.tree_context_menu import TreeContextMenu
from tests.end2end.helpers.screens.project_index.screen_project_index import (
    Screen_ProjectIndex,
)

DOCUMENT_TITLE = "Software"
SEED_AUTHOR = Actor("Seed", "seed@example.org")
WAIT_SECONDS = 60.0
UPSTREAM_PROJECT = "satellites/sys"

SIGN_IN = '[data-testid="sign-in"]'
ISIS_OPEN_BUTTON = '[data-name="isis"] [data-testid="catalog-project-open"]'
FOLDER_INPUT = '[data-testid="folder-input"]'
FOLDER_SUBMIT = '[data-testid="folder-submit"]'
MENU_ACTION = "tree-dependencies-action"
SCREEN = '[data-testid="app-screen"]'
EMPTY = '[data-testid="dependency-empty"]'
PROJECT_SELECT = '[data-testid="dependency-project-select"]'
DOCUMENT_INPUT = '[data-testid="dependency-document-input"]'
ALIAS_INPUT = '[data-testid="dependency-alias-input"]'
EDITIONS_ACTION = '[data-testid="dependency-editions-action"]'
EDITION_OPTION = '[data-testid="dependency-edition-option"]'
FETCH_ACTION = '[data-testid="dependency-fetch-action"]'
READY_MESSAGE = '[data-testid="dependency-ready-message"]'
ADD_ACTION = '[data-testid="dependency-add-action"]'
DONE_MESSAGE = '[data-testid="dependency-done-message"]'
SYS_ROW = '[data-testid="dependency-row"][data-alias="SYS"]'
SYS_ROW_STATE = f'{SYS_ROW} [data-testid="dependency-row-state"]'
REMOVE_ACTION = f'{SYS_ROW} [data-testid="dependency-remove-action"]'
REFERENCE = '[data-testid="dependency-reference"]'
REMOVE_CONFIRM = '[data-testid="dependency-remove-confirm-action"]'

UPSTREAM_DOCUMENT = """[DOCUMENT]
TITLE: System specification
UID: SYS-SPEC

[REQUIREMENT]
UID: REQ-001
TITLE: First
STATEMENT: The system shall work.
"""
# The project already writes the relation: it is not resolved before the
# dependency is added, and the project opens all the same, because its file of
# dependencies exists and declares none. Without the file, the project would
# not open.
EMPTY_DEPENDENCIES = '{\n  "version": 1,\n  "dependencies": []\n}\n'
SOFTWARE_DOCUMENT = """[DOCUMENT]
TITLE: Software

[REQUIREMENT]
UID: SW-001
TITLE: First software requirement
STATEMENT: The software shall work.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-001
"""
CONFIGURATION = (
    "from strictdoc.core.project_config import ProjectConfig\n"
    "\n"
    "\n"
    "def create_config() -> ProjectConfig:\n"
    '    return ProjectConfig(project_title="Software")\n'
)
# The words that the user never reads (the tool, and its names for things).
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|merge|"
    r"merged|branch|origin|repository|rebase|tag|tags|sha)\b",
    re.IGNORECASE,
)
# A synchronous request of the page, with its cookie: the status of the answer.
STATUS_SCRIPT = (
    "var request = new XMLHttpRequest();"
    "request.open(arguments[0], arguments[1], false);"
    "request.setRequestHeader('Content-Type',"
    " 'application/x-www-form-urlencoded');"
    "request.send(arguments[2]);"
    "return request.status;"
)


def _create_upstream(git_root: str) -> str:
    """
    The repository of the upstream project, as the fake GitLab serves it, with
    the editions A and B of SYS-SPEC. It returns the bare repository.
    """
    work_path = os.path.join(os.path.dirname(git_root), "upstream_work")
    os.makedirs(work_path)
    work_repo = Repo.init(work_path, initial_branch="main")
    for edition_, statement_ in (
        ("A", "The system shall work."),
        ("B", "The system shall work well."),
    ):
        Path(work_path, "system.sdoc").write_text(
            UPSTREAM_DOCUMENT.replace("The system shall work.", statement_),
            encoding="utf-8",
        )
        work_repo.index.add(["system.sdoc"])
        work_repo.index.commit(
            f"Edition {edition_}", author=SEED_AUTHOR, committer=SEED_AUTHOR
        )
        work_repo.create_tag(f"SYS-SPEC/{edition_}", message=edition_)
    work_repo.close()
    bare_path = os.path.join(git_root, GROUP_PATH, *UPSTREAM_PROJECT.split("/"))
    os.makedirs(os.path.dirname(bare_path))
    bare_path += ".git"
    Repo.clone_from(work_path, bare_path, bare=True).close()
    return bare_path


def _create_remote(root: str) -> Tuple[str, str]:
    """The bare repository of the project, that follows no dependency."""
    work_path = os.path.join(root, "remote_work")
    os.makedirs(work_path)
    Path(work_path, "software.sdoc").write_text(
        SOFTWARE_DOCUMENT, encoding="utf-8"
    )
    Path(work_path, "strictdoc_config.py").write_text(
        CONFIGURATION, encoding="utf-8"
    )
    Path(work_path, "strictdoc_dependencies.json").write_text(
        EMPTY_DEPENDENCIES, encoding="utf-8"
    )
    work_repo = Repo.init(work_path, initial_branch="main")
    work_repo.index.add(
        ["software.sdoc", "strictdoc_config.py", "strictdoc_dependencies.json"]
    )
    work_repo.index.commit("Seed", author=SEED_AUTHOR, committer=SEED_AUTHOR)
    work_repo.close()
    bare_path = os.path.join(root, "remote.git")
    Repo.clone_from(work_path, bare_path, bare=True).close()
    return f"file://{bare_path}", bare_path


def _get_last_message(bare_path: str) -> str:
    repo = Repo(bare_path)
    try:
        return str(repo.commit("main").message).strip()
    finally:
        repo.close()


def _wait_for(condition: Callable[[], Any], seconds: float, why: str) -> Any:
    deadline = time.monotonic() + seconds
    while True:
        found = condition()
        if found:
            return found
        assert time.monotonic() < deadline, why
        time.sleep(0.25)


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    def test_001_an_administrator_adds_then_removes_a_dependency(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            _create_upstream(os.path.join(root, "git"))
            remote_url, remote_path = _create_remote(root)
            workspace = os.path.join(root, "workspace")
            with self._create_server(
                remote_url, "admins", os.path.join(root, "git")
            ) as test_server:
                self._open_project(test_server, workspace)
                documents = Path(workspace, "software.sdoc").read_bytes()

                TreeContextMenu(self).do_click_action(MENU_ACTION)
                self.wait_for_element(EMPTY)
                self.assert_text("This project has no dependency.", EMPTY)
                self._assert_no_tool_word()

                # The project is chosen in the catalog, the document by its
                # identifier.
                self.select_option_by_value(PROJECT_SELECT, UPSTREAM_PROJECT)
                self.type(DOCUMENT_INPUT, "SYS-SPEC")
                self.click(EDITIONS_ACTION)
                self.wait_for_element(EDITION_OPTION)
                options = self.find_elements(EDITION_OPTION)
                assert [
                    option_.get_attribute("data-edition") for option_ in options
                ] == ["B", "A"]
                assert options[0].is_selected()
                assert not options[1].is_selected()
                assert self.get_attribute(ALIAS_INPUT, "value") == "SYS"
                self._assert_no_tool_word()

                self.click(FETCH_ACTION)
                self.wait_for_element(READY_MESSAGE)
                self.assert_text(
                    "The edition B of SYS-SPEC is on this computer.",
                    READY_MESSAGE,
                )
                self.assert_text("Add the dependency SYS", ADD_ACTION)
                self._assert_no_tool_word()
                self.click(ADD_ACTION)

                self.wait_for_element(DONE_MESSAGE)
                self.assert_text("The dependency SYS is added.", DONE_MESSAGE)
                self.assert_text("Loaded", SYS_ROW_STATE)
                self._assert_no_tool_word()
                assert os.path.isfile(
                    os.path.join(workspace, "strictdoc_dependencies.json")
                )
                # The document of the other project is loaded, read only.
                self.open(
                    self._get_origin() + "/_dependencies/SYS/SYS-SPEC.html"
                )
                self.assert_text("System specification [SYS, SYS-SPEC/B]")
                self.assert_text("SYS:REQ-001")
                _wait_for(
                    lambda: (
                        _get_last_message(remote_path)
                        == "feat(doc): depend on SYS-SPEC/B as SYS"
                    ),
                    WAIT_SECONDS,
                    "The server of the project did not get the change.",
                )

                # The removal tells what stays, then changes no document.
                self.open(self._get_origin() + "/dependencies")
                self.click(REMOVE_ACTION)
                self.wait_for_element(REFERENCE)
                self.assert_text("SW-001 → SYS:REQ-001 (Parent)", REFERENCE)
                self.assert_text(
                    "1 relation of this project points to SYS.", SCREEN
                )
                self._assert_no_tool_word()
                self.click(REMOVE_CONFIRM)

                self.wait_for_element(DONE_MESSAGE)
                self.assert_text("The dependency SYS is removed.", DONE_MESSAGE)
                self.assert_text("This project has no dependency.", EMPTY)
                self._assert_no_tool_word()
                assert (
                    Path(workspace, "software.sdoc").read_bytes() == documents
                )
                _wait_for(
                    lambda: (
                        _get_last_message(remote_path)
                        == "feat(doc): drop the dependency SYS"
                    ),
                    WAIT_SECONDS,
                    "The server of the project did not get the removal.",
                )

    def test_002_an_author_has_no_entry_and_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            _create_upstream(os.path.join(root, "git"))
            remote_url, _ = _create_remote(root)
            workspace = os.path.join(root, "workspace")
            with self._create_server(
                remote_url, "authors", os.path.join(root, "git")
            ) as test_server:
                self._open_project(test_server, workspace)

                # The entry of the menu is shown, and cannot be used.
                TreeContextMenu(self).do_open()
                self.assert_element(
                    f'[data-testid="{MENU_ACTION}"][aria-disabled="true"]'
                )
                forged = "alias=SYS&project=satellites%2Fsys&document=SYS-SPEC&edition=B"
                assert (
                    self.execute_script(
                        STATUS_SCRIPT, "GET", "/dependencies", ""
                    )
                    == 403
                )
                assert (
                    self.execute_script(
                        STATUS_SCRIPT,
                        "POST",
                        "/actions/dependencies/add",
                        forged,
                    )
                    == 403
                )
                assert (
                    Path(workspace, "strictdoc_dependencies.json").read_text(
                        encoding="utf-8"
                    )
                    == EMPTY_DEPENDENCIES
                )

    # ---- Steps

    @contextmanager
    def _create_server(
        self, remote_url: str, group: str, git_root: str
    ) -> Iterator[DesktopTestServer]:
        """A server of the application, and the user in this Keycloak group."""
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        with FakeGitLab() as fake_gitlab:
            fake_gitlab.git_root = git_root
            fake_gitlab.add_project(
                1, "ISIS", remote_url, DEVELOPER, subgroup="satellites"
            )
            fake_gitlab.add_project(
                2, "SYS", "file:///unused", DEVELOPER, subgroup="satellites"
            )
            fake_gitlab.keycloak_groups = [
                f"/strictdoc/satellites/isis/{group}",
                "/strictdoc/satellites/sys/readers",
                *OTHER_GROUPS,
            ]
            with DesktopTestServer(
                input_path=test_setup.path_to_sandbox,
                gitlab_url=fake_gitlab.url,
                oauth_client_id=CLIENT_ID,
                gitlab_projects_root=GROUP_PATH,
            ) as test_server:
                yield test_server

    def _open_project(self, server: DesktopTestServer, workspace: str) -> None:
        os.makedirs(workspace)
        self.open(server.get_start_url())
        self.click(SIGN_IN)
        self.click(ISIS_OPEN_BUTTON)
        self.type(FOLDER_INPUT, workspace)
        self.click(FOLDER_SUBMIT)
        self.assert_text(DOCUMENT_TITLE)
        Screen_ProjectIndex(self).assert_on_screen()

    def _assert_no_tool_word(self) -> None:
        visible = self.get_text(SCREEN)
        assert BANNED_WORDS.findall(visible) == [], visible

    def _get_origin(self) -> str:
        parts = re.match(r"^(https?://[^/]+)", self.get_current_url())
        assert parts is not None
        return parts.group(1)
