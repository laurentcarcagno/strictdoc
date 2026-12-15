"""
The publication of a version in the desktop application is the one of a
document: the window lists the documents that the user publishes, the version
is named after the identifier of the document (DOC/A1, then DOC/A), and the
menu is open to an author named as owner. A publisher also moves a document.
"""

import os
import re
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List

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

DOCUMENT_TITLE = "Document to publish"
NO_UID_TITLE = "Document without identifier"
DOCUMENT_MID = "1d6c2b5f8a9e4e1fb7c3a0d4e5f60a11"
SEED_AUTHOR = Actor("Seed", "seed@example.org")

SIGN_IN = '[data-testid="sign-in"]'
OPEN_BUTTON = '[data-testid="catalog-project-open"]'
FOLDER_INPUT = '[data-testid="folder-input"]'
FOLDER_SUBMIT = '[data-testid="folder-submit"]'
CANCEL = '[data-testid="form-cancel-action"]'
SUBMIT = '[data-testid="form-submit-action"]'
DIALOG = '[data-testid="publish-dialog"]'
PUBLISH_ACTION = "tree-publish-action"
WAIT_SECONDS = 40.0

ROW = '[data-testid="publish-document-row"]'
DOC_ROW = f'{ROW}[data-document-uid="DOC"]'
NO_UID_ROW = f'{ROW}[data-document-uid=""]'
DOCUMENT_NODE = "//a[@data-testid='tree-file-link'][@data-rel-path='doc.sdoc']"
FOLDER_NODE = (
    "//*[@data-testid='tree-folder-node']"
    "[.//*[@data-testid='tree-folder-title'][normalize-space(.)='folder/']]"
)

# The words that the user never reads (the tool, and its names for things).
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|merge|"
    r"merged|branch|origin|repository|rebase|tag|tags|sha)\b",
    re.IGNORECASE,
)


def _build_document(
    title: str, uid: str, mid: str, requirement_mid: str, owners: str
) -> str:
    return (
        "[DOCUMENT]\n"
        f"MID: {mid}\n"
        f"TITLE: {title}\n"
        + (f"UID: {uid}\n" if uid != "" else "")
        + "OPTIONS:\n"
        "  ENABLE_MID: True\n"
        + (f"METADATA:\n  OWNERS: {owners}\n" if owners != "" else "")
        + "\n[REQUIREMENT]\n"
        f"MID: {requirement_mid}\n"
        f"UID: REQ-{mid[:4]}\n"
        "STATEMENT: The system shall brake.\n"
    )


def _create_remote(
    root: str,
    *,
    owners: str = "",
    other_title: str = NO_UID_TITLE,
    other_uid: str = "",
    folder: bool = False,
) -> Dict[str, str]:
    """
    A bare repository of a document with an identifier (DOC) and of a second
    one. It returns the URL of the remote and the path of the repository.
    """
    work_path = os.path.join(root, "remote_work")
    os.makedirs(work_path)
    files = {
        "doc.sdoc": _build_document(
            DOCUMENT_TITLE,
            "DOC",
            DOCUMENT_MID,
            "2e7d3c6a9b0f4f2ac8d4b1e5f6a70b22",
            owners,
        ),
        "other.sdoc": _build_document(
            other_title,
            other_uid,
            "3f8e4d7bac104a3bd9e5c2f6a7b81c33",
            "4a9f5e8cbd214b4ce0f6d3a7b8c92d44",
            "",
        ),
    }
    if folder:
        os.makedirs(os.path.join(work_path, "folder"))
        files["folder/inside.sdoc"] = _build_document(
            "Inside the folder",
            "INSIDE",
            "5bae6f9dce324c5df1a7e4b8c9da3e55",
            "6cbf70aedf434d6e02b8f5c9daeb4f66",
            "",
        )
    for name_, text_ in files.items():
        Path(work_path, name_).write_text(text_, encoding="utf-8")
    work_repo = Repo.init(work_path, initial_branch="main")
    work_repo.index.add(list(files))
    work_repo.index.commit("Seed", author=SEED_AUTHOR, committer=SEED_AUTHOR)
    work_repo.close()
    bare_path = os.path.join(root, "remote.git")
    Repo.clone_from(work_path, bare_path, bare=True).close()
    return {"url": f"file://{bare_path}", "path": bare_path}


def _get_server_tags(bare_path: str) -> List[str]:
    repo = Repo(bare_path)
    try:
        return sorted(tag_.name for tag_ in repo.tags)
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
    def test_001_a_document_is_published_as_A1_then_as_A(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            remote = _create_remote(root)
            with self._create_server(remote["url"], "admins") as server:
                self._open_project(server, root)
                self._open_publication()
                self.assert_text(
                    "A1", f"{DOC_ROW} [data-testid='publish-next-draft']"
                )
                self.assert_element(
                    f'{NO_UID_ROW} [data-testid="publish-document"][disabled]'
                )
                self.assert_text(
                    "has no identifier",
                    f'{NO_UID_ROW} [data-testid="publish-document-refusal"]',
                )
                visible = self.get_text(DIALOG)
                assert BANNED_WORDS.findall(visible) == [], visible

                self.click(f'{DOC_ROW} [data-testid="publish-document"]')
                self.click('[data-testid="publish-draft"]')
                self.click(SUBMIT)
                self._wait_for_text(
                    '[data-testid="publish-done"]',
                    f"Version A1 of {DOCUMENT_TITLE} is published.",
                )
                assert _get_server_tags(remote["path"]) == ["DOC/A1"]

                self.click(CANCEL)
                self._open_publication()
                self.assert_text(
                    "A1", f'{DOC_ROW} [data-testid="publish-latest"]'
                )
                self.assert_text(
                    "A2", f'{DOC_ROW} [data-testid="publish-next-draft"]'
                )
                self.assert_text(
                    "A", f'{DOC_ROW} [data-testid="publish-next-major"]'
                )
                self.click(f'{DOC_ROW} [data-testid="publish-document"]')
                self.click('[data-testid="publish-major"]')
                self.click(SUBMIT)
                self._wait_for_text(
                    '[data-testid="publish-done"]',
                    f"Version A of {DOCUMENT_TITLE} is published.",
                )
                assert _get_server_tags(remote["path"]) == ["DOC/A", "DOC/A1"]

                self.open(f"{self._get_origin()}/versions/{DOCUMENT_MID}")
                self.wait_for_element('[data-testid="versions-table"]')
                editions = [
                    row_.text.split()[0]
                    for row_ in self.find_elements(
                        '[data-testid="versions-table"] '
                        '[data-testid="versions-row"]'
                    )
                ]
                assert editions == ["A", "A1"], editions

    def test_002_an_author_named_in_owners_publishes_from_the_menu(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as root:
            remote = _create_remote(
                root, owners="jdupont", other_title="Other", other_uid="OTHER"
            )
            with self._create_server(remote["url"], "authors") as server:
                self._open_project(server, root)
                TreeContextMenu(self).do_open()
                self.assert_element(
                    f'[data-testid="{PUBLISH_ACTION}"]:not([aria-disabled="true"])'
                )
                self._open_publication()
                rows = self.find_elements(ROW)
                assert len(rows) == 1
                self.assert_element(DOC_ROW)

                self.click(SUBMIT)
                self._wait_for_text(
                    '[data-testid="publish-done"]',
                    f"Version A1 of {DOCUMENT_TITLE} is published.",
                )
                assert _get_server_tags(remote["path"]) == ["DOC/A1"]

    def test_003_a_publisher_moves_a_document(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            remote = _create_remote(root, folder=True)
            with self._create_server(remote["url"], "publishers") as server:
                self._open_project(server, root)
                self.assert_element(DOCUMENT_NODE, by="xpath")

                TreeContextMenu(self).do_drag_and_drop(
                    DOCUMENT_NODE, FOLDER_NODE
                )

                self.assert_element(
                    "//a[@data-testid='tree-file-link']"
                    "[@data-rel-path='folder/doc.sdoc']",
                    by="xpath",
                )
                self.assert_element_not_present(DOCUMENT_NODE, by="xpath")

    def test_004_an_author_who_owns_no_document_is_told_so(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            remote = _create_remote(
                root,
                owners="somebody-else",
                other_title="Other",
                other_uid="OTHER",
            )
            with self._create_server(remote["url"], "authors") as server:
                self._open_project(server, root)
                TreeContextMenu(self).do_click_action(PUBLISH_ACTION)
                self.wait_for_element(DIALOG)

                self.assert_text(
                    "No document of this project is yours to publish",
                    f'{DIALOG} [data-testid="publish-refusal"]',
                )
                self.assert_element_not_present(ROW)
                self.assert_element_not_present('[data-testid="publish-draft"]')
                assert _get_server_tags(remote["path"]) == []

    # ---- Steps

    @contextmanager
    def _create_server(
        self, remote_url: str, group: str
    ) -> Iterator[DesktopTestServer]:
        """A server of the application, and the user in this Keycloak group."""
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        with FakeGitLab() as fake_gitlab:
            fake_gitlab.add_project(
                1, "ISIS", remote_url, DEVELOPER, subgroup="satellites"
            )
            fake_gitlab.keycloak_groups = [
                f"/strictdoc/satellites/isis/{group}",
                *OTHER_GROUPS,
            ]
            with DesktopTestServer(
                input_path=test_setup.path_to_sandbox,
                gitlab_url=fake_gitlab.url,
                oauth_client_id=CLIENT_ID,
                gitlab_projects_root=GROUP_PATH,
            ) as test_server:
                yield test_server

    def _open_project(self, server: DesktopTestServer, root: str) -> None:
        self.open(server.get_start_url())
        self.click(SIGN_IN)
        self.click(OPEN_BUTTON)
        folder = os.path.join(root, "workspace")
        os.makedirs(folder)
        self.type(FOLDER_INPUT, folder)
        self.click(FOLDER_SUBMIT)
        self.assert_text(DOCUMENT_TITLE)
        Screen_ProjectIndex(self).assert_on_screen()

    def _open_publication(self) -> None:
        TreeContextMenu(self).do_click_action(PUBLISH_ACTION)
        self.wait_for_element(DIALOG)
        self.wait_for_element(ROW)

    def _get_origin(self) -> str:
        parts = re.match(r"^(https?://[^/]+)", self.get_current_url())
        assert parts is not None
        return parts.group(1)

    def _wait_for_text(self, selector: str, expected: str) -> None:
        _wait_for(
            lambda: expected in self.get_text(selector),
            WAIT_SECONDS,
            f"{expected!r} did not appear.",
        )
