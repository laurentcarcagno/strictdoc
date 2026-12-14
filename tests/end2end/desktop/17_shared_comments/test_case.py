"""
The comments of a reader or a reviewer are shared: the commit that the
application makes for a comment goes to the server without any action of the
user, and arrives in the clone of the author.

The project is shared with an author: a second clone of the same server. The
role of the user comes from the Keycloak groups of the token. A reader that the
document names in REVIEWERS has the role of reviewer on this document only.

When a colleague changes the same node meanwhile, the comments of both sides
are merged by their id: the user gets no window, and the merge arrives at the
server with the comment.
"""

import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, List, Optional, Tuple

import pytest
from git import Actor, Repo
from selenium.webdriver.common.by import By

from strictdoc.features.comments.model import (
    Comment,
    format_comment,
    parse_comment,
)
from strictdoc.features.desktop.settings import load_settings
from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.desktop.fake_gitlab import (
    CLIENT_ID,
    DEVELOPER,
    DISPLAY_NAME,
    EMAIL,
    GROUP_PATH,
    OTHER_GROUPS,
    USERNAME,
    FakeGitLab,
)
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.screens.project_index.screen_project_index import (
    Screen_ProjectIndex,
)

DOCUMENT_TITLE = "Document to review"
SEED_AUTHOR = Actor("Seed", "seed@example.org")
COLLEAGUE = Actor("Colleague", "colleague@example.org")
COMMENT_TEXT = "This is not testable."
STATEMENT = "The system shall brake."
WAIT_SECONDS = 40.0
DIALOG = '[data-testid="sync-conflict-dialog"]'

SIGN_IN = '[data-testid="sign-in"]'
OPEN_BUTTON = '[data-testid="catalog-project-open"]'
FOLDER_INPUT = '[data-testid="folder-input"]'
FOLDER_SUBMIT = '[data-testid="folder-submit"]'
INDICATOR = '[data-testid="desktop-indicator"]'
COMMENT_ACTION = '[data-testid="node-comment-action"]'
COMMENT_FORM = '[data-testid="comment-form"]'
COMMENT_BODY = '[data-testid="comment-new-body"]'
COMMENT_ADD = '[data-testid="comment-add"]'
COMMENT_AUTHOR = '[data-testid="comment-author"]'
DOCUMENT_HEAD = (
    "[DOCUMENT]\n"
    "MID: 1d6c2b5f8a9e4e1fb7c3a0d4e5f60a11\n"
    f"TITLE: {DOCUMENT_TITLE}\n"
    "OPTIONS:\n"
    "  ENABLE_MID: True\n"
)
DOCUMENT_BODY = (
    "\n"
    "[REQUIREMENT]\n"
    "MID: 2e7d3c6a9b0f4f2ac8d4b1e5f6a70b22\n"
    "UID: REQ-1\n"
    f"STATEMENT: {STATEMENT}\n"
    "\n"
    "[REQUIREMENT]\n"
    "MID: 3f8e4d7bac104a3bd9e5c2f6a7b81c33\n"
    "UID: REQ-2\n"
    "STATEMENT: The system shall steer.\n"
)
DOCUMENT = DOCUMENT_HEAD + DOCUMENT_BODY
DOCUMENT_NAMING_THE_USER = (
    DOCUMENT_HEAD + f"METADATA:\n  REVIEWERS: {USERNAME}\n" + DOCUMENT_BODY
)


def _create_remote(root: str, document: str) -> Tuple[str, str]:
    """A bare repository of the document, with the feature of the comments."""
    work_path = os.path.join(root, "remote_work")
    os.makedirs(work_path)
    Path(work_path, "doc.sdoc").write_text(document, encoding="utf-8")
    Path(work_path, "strictdoc.toml").write_text(
        '[project]\nfeatures = ["COMMENTS"]\n', encoding="utf-8"
    )
    work_repo = Repo.init(work_path, initial_branch="main")
    work_repo.index.add(["doc.sdoc", "strictdoc.toml"])
    work_repo.index.commit("Seed", author=SEED_AUTHOR, committer=SEED_AUTHOR)
    work_repo.close()
    bare_path = os.path.join(root, "remote.git")
    Repo.clone_from(work_path, bare_path, bare=True).close()
    return f"file://{bare_path}", bare_path


def _count_commits(path: str) -> int:
    repo = Repo(path)
    try:
        return len(list(repo.iter_commits("main")))
    finally:
        repo.close()


def _get_last_author_email(path: str) -> str:
    repo = Repo(path)
    try:
        return str(repo.commit("main").author.email)
    finally:
        repo.close()


def _wait_for(condition: Callable[[], bool], seconds: float, why: str) -> None:
    deadline = time.monotonic() + seconds
    while True:
        if condition():
            return
        assert time.monotonic() < deadline, why
        time.sleep(0.25)


def _read_server(bare_path: str, name: str = "doc.sdoc") -> str:
    repo = Repo(bare_path)
    try:
        return str(repo.git.show(f"main:{name}", strip_newline_in_stdout=False))
    finally:
        repo.close()


def _count_parents(bare_path: str) -> int:
    repo = Repo(bare_path)
    try:
        return len(repo.commit("main").parents)
    finally:
        repo.close()


def _get_comments(text: str) -> List[Comment]:
    """The comments of a document text, in the order of the file."""
    return [
        parse_comment(part_.split("<<<")[0])
        for part_ in text.split("COMMENT: >>>\n")[1:]
    ]


def _push_change_of_colleague(
    remote_url: str, root: str, old_text: str, new_text: str
) -> None:
    """The colleague changes the document, commits it and sends it."""
    path = os.path.join(root, f"colleague_{time.monotonic_ns()}")
    repo = Repo.clone_from(remote_url, path)
    document = Path(path, "doc.sdoc")
    text = document.read_text(encoding="utf-8")
    assert old_text in text
    document.write_text(text.replace(old_text, new_text), encoding="utf-8")
    repo.index.add(["doc.sdoc"])
    repo.index.commit("Change", author=COLLEAGUE, committer=COLLEAGUE)
    repo.git.push("origin", "main")
    repo.close()


@contextmanager
def _create_environment(
    remote_url: str, role_group: str
) -> Iterator[Tuple[FakeGitLab, str]]:
    with FakeGitLab() as fake_gitlab:
        # Developer in GitLab for everybody: the group of Keycloak decides.
        fake_gitlab.add_project(
            1, "ISIS", remote_url, DEVELOPER, subgroup="satellites"
        )
        fake_gitlab.keycloak_groups = [
            f"/strictdoc/satellites/isis/{role_group}",
            *OTHER_GROUPS,
        ]
        with tempfile.TemporaryDirectory() as user_path:
            yield fake_gitlab, user_path


def _get_head(path: str) -> str:
    repo = Repo(path)
    try:
        return str(repo.commit("main").hexsha)
    finally:
        repo.close()


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    def test_001_the_comment_of_a_reviewer_reaches_the_clone_of_the_author(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as root:
            remote_url, bare_path = _create_remote(root, DOCUMENT)
            author = Repo.clone_from(remote_url, os.path.join(root, "author"))
            commits = _count_commits(bare_path)

            with self._open_project(remote_url, root, "reviewers"):
                self._add_comment_to_first_node(COMMENT_TEXT)

                _wait_for(
                    lambda: _count_commits(bare_path) == commits + 1,
                    WAIT_SECONDS,
                    "The comment did not reach the server.",
                )
                assert _get_last_author_email(bare_path) == EMAIL
                self._assert_indicator_is_not_read_only()

            self._assert_comment_in_clone(author)
            author.close()

    def test_002_a_reader_named_in_the_document_comments_and_it_is_sent(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as root:
            remote_url, bare_path = _create_remote(
                root, DOCUMENT_NAMING_THE_USER
            )
            author = Repo.clone_from(remote_url, os.path.join(root, "author"))
            commits = _count_commits(bare_path)

            with self._open_project(remote_url, root, "readers"):
                self._add_comment_to_first_node(COMMENT_TEXT)

                _wait_for(
                    lambda: _count_commits(bare_path) == commits + 1,
                    WAIT_SECONDS,
                    "The comment did not reach the server.",
                )
                assert _get_last_author_email(bare_path) == EMAIL
                self._assert_indicator_is_not_read_only()

            self._assert_comment_in_clone(author)
            author.close()

    def test_003_a_reader_who_is_not_named_cannot_comment(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            remote_url, bare_path = _create_remote(root, DOCUMENT)
            commits = _count_commits(bare_path)
            head = _get_head(bare_path)

            with self._open_project(remote_url, root, "readers"):
                screen_document = Screen_ProjectIndex(
                    self
                ).do_click_on_first_document()
                screen_document.assert_on_screen_document()
                node_xpath = screen_document.get_node(1).node_xpath
                action = f"{node_xpath}//*[@data-testid='node-comment-action']"
                self.wait_for_element_present(
                    f'{COMMENT_ACTION}[aria-disabled="true"]'
                )
                assert (
                    self.get_attribute(COMMENT_ACTION, "title")
                    == "Only the reviewers of this document can comment"
                )

                # The stylesheet gives a disabled button no pointer events,
                # so a mouse click goes through it. A script click reaches
                # the handler of the page, which must ignore it as well.
                self.hover(node_xpath, by=By.XPATH)
                self.execute_script(
                    "arguments[0].click();",
                    self.find_element(action, by=By.XPATH),
                )

                assert not self.is_element_visible(COMMENT_FORM)
                time.sleep(5)
                assert _get_head(bare_path) == head
                assert _count_commits(bare_path) == commits

    def test_004_a_comment_and_a_change_of_the_same_node_need_no_window(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as root:
            remote_url, bare_path = _create_remote(root, DOCUMENT)

            with self._open_project(
                remote_url, root, "reviewers"
            ) as test_server:
                _push_change_of_colleague(
                    remote_url,
                    root,
                    f"STATEMENT: {STATEMENT}\n",
                    "STATEMENT: The system shall brake hard.\n"
                    "RATIONALE: The road may be wet.\n",
                )
                self._add_comment_to_first_node(COMMENT_TEXT)
                # The colleague sent first: the comment is not accepted by the
                # server, the application says that an update is needed.
                head = _get_head(bare_path)
                _wait_for(
                    lambda: (
                        self.is_element_present(INDICATOR)
                        and self.get_attribute(INDICATOR, "data-state")
                        == "update_needed"
                    ),
                    WAIT_SECONDS,
                    "The refusal of the server was not shown.",
                )
                assert _get_head(bare_path) == head
                assert _count_parents(bare_path) == 1
                self._trigger_update(test_server)

                # The merge reaches the server, made by the user.
                _wait_for(
                    lambda: self._is_merge_received_without_window(bare_path),
                    WAIT_SECONDS,
                    "The merge was not received by the server.",
                )
                assert _get_last_author_email(bare_path) == EMAIL
                text = _read_server(bare_path)
                assert "brake hard" in text and "may be wet" in text
                [comment] = _get_comments(text)
                assert comment.author == USERNAME
                assert comment.body == COMMENT_TEXT
                self.assert_element_not_present(DIALOG)
                if self.is_element_present(INDICATOR):
                    assert self.get_attribute(INDICATOR, "data-state") not in (
                        "merge_waiting",
                        "update_blocked",
                    )

    def test_005_two_comments_on_the_same_node_are_both_kept_in_order(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as root:
            remote_url, bare_path = _create_remote(root, DOCUMENT)
            remark = format_comment(
                Comment(
                    body="Colleague remark.",
                    id="c0ffee01",
                    author="colleague",
                    date="2026-01-01T00:00:00Z",
                )
            )

            with self._open_project(remote_url, root, "authors") as test_server:
                _push_change_of_colleague(
                    remote_url,
                    root,
                    f"STATEMENT: {STATEMENT}\n",
                    f"STATEMENT: {STATEMENT}\nCOMMENT: >>>\n{remark}\n<<<\n",
                )
                self._add_comment_to_first_node(COMMENT_TEXT)
                self._trigger_update(test_server)

                _wait_for(
                    lambda: self._is_merge_received_without_window(bare_path),
                    WAIT_SECONDS,
                    "The merge was not received by the server.",
                )
                text = _read_server(bare_path)
                comments = _get_comments(text)
                assert [comment_.id for comment_ in comments][0] == "c0ffee01"
                assert [comment_.body for comment_ in comments] == [
                    "Colleague remark.",
                    COMMENT_TEXT,
                ]
                assert comments[1].author == USERNAME
                self.assert_element_not_present(DIALOG)
                assert (
                    Path(root, "workspace", "doc.sdoc").read_text(
                        encoding="utf-8"
                    )
                    == text
                )

    def _open_project(
        self, remote_url: str, root: str, role_group: str
    ) -> "_RunningApplication":
        return _RunningApplication(self, remote_url, root, role_group)

    def _add_comment_to_first_node(self, text: str) -> None:
        screen_document = Screen_ProjectIndex(self).do_click_on_first_document()
        screen_document.assert_on_screen_document()
        node_xpath = screen_document.get_node(1).node_xpath
        self.wait_for_element_present(COMMENT_ACTION)
        self.hover_and_click(
            hover_selector=node_xpath,
            click_selector=(
                f"{node_xpath}//*[@data-testid='node-comment-action']"
            ),
            hover_by=By.XPATH,
            click_by=By.XPATH,
        )
        body = f"{node_xpath}//*[@data-testid='comment-new-body']"
        self.type(body, text, by=By.XPATH)
        # The page disables the whole form for a role below the one it needs.
        form = f"{node_xpath}//*[@data-testid='comment-form']"
        assert (
            self.get_attribute(
                form, "aria-disabled", by=By.XPATH, hard_fail=False
            )
            is None
        )
        add = f"{node_xpath}//*[@data-testid='comment-add']"
        self.click(add, by=By.XPATH)
        self.wait_for_element(COMMENT_AUTHOR)
        self.assert_text(text, '[data-testid="comments-panel"]')

    def _is_merge_received_without_window(self, bare_path: str) -> bool:
        """True when the server has the merge; fails if a window opened."""
        assert not self.is_element_present(DIALOG), "A window was opened."
        return _count_parents(bare_path) == 2

    def _trigger_update(self, test_server: DesktopTestServer) -> None:
        """Open the project again, as the user would: it asks for an update."""
        identifier = next(
            iter(
                load_settings(
                    Path(test_server.get_settings_path())
                ).project_folders
            )
        )
        prefix = f"strictdoc_desktop_session_{test_server.server_port}"
        cookies = "; ".join(
            f"{cookie_['name']}={cookie_['value']}"
            for cookie_ in self.driver.get_cookies()
            if cookie_["name"] == prefix
        )
        assert cookies != "", "The window has no session cookie."
        request = urllib.request.Request(
            f"http://127.0.0.1:{test_server.server_port}/projects/open",
            data=urllib.parse.urlencode({"identifier": identifier}).encode(),
            headers={"Cookie": cookies},
            method="POST",
        )
        opener = urllib.request.build_opener(_NoRedirect())
        try:
            opener.open(request, timeout=30)
        except urllib.error.HTTPError as error:
            assert error.code == 303, error

    def _assert_indicator_is_not_read_only(self) -> None:
        if self.is_element_present(INDICATOR):
            assert self.get_attribute(INDICATOR, "data-state") != "read_only"

    @staticmethod
    def _assert_comment_in_clone(author: Repo) -> None:
        author.git.pull("origin", "main")
        text = Path(author.working_tree_dir or "", "doc.sdoc").read_text(
            encoding="utf-8"
        )
        blocks = [
            part_.split("<<<")[0] for part_ in text.split("COMMENT: >>>\n")[1:]
        ]
        assert len(blocks) == 1
        comment = parse_comment(blocks[0])
        assert comment.author == USERNAME
        assert comment.body == COMMENT_TEXT
        # Only the comment was added: the statements are as they were.
        without_comment = re.sub(
            r"COMMENT: >>>\n.*?<<<\n", "", text, flags=re.S
        )
        assert STATEMENT in without_comment
        assert "The system shall steer." in without_comment


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any, **__: Any) -> None:
        return None


class _RunningApplication:
    """The application of the user, signed in, with the project cloned."""

    def __init__(
        self, case: DesktopCase, remote_url: str, root: str, role_group: str
    ) -> None:
        self._case = case
        self._remote_url = remote_url
        self._root = root
        self._role_group = role_group
        self._stack: Optional[ExitStack] = None

    def __enter__(self) -> DesktopTestServer:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        self._stack = ExitStack()
        fake_gitlab, _ = self._stack.enter_context(
            _create_environment(self._remote_url, self._role_group)
        )
        user_path = self._stack.enter_context(tempfile.TemporaryDirectory())
        test_server = self._stack.enter_context(
            DesktopTestServer(
                input_path=test_setup.path_to_sandbox,
                gitlab_url=fake_gitlab.url,
                oauth_client_id=CLIENT_ID,
                gitlab_projects_root=GROUP_PATH,
                user_path=user_path,
            )
        )
        workspace = os.path.join(self._root, "workspace")
        os.makedirs(workspace)
        case = self._case
        case.open(test_server.get_start_url())
        case.click(SIGN_IN)
        case.assert_text(DISPLAY_NAME)
        case.click(OPEN_BUTTON)
        case.type(FOLDER_INPUT, workspace)
        case.click(FOLDER_SUBMIT)
        case.assert_text(DOCUMENT_TITLE)
        return test_server

    def __exit__(self, *arguments: Any) -> None:
        assert self._stack is not None
        self._stack.close()
