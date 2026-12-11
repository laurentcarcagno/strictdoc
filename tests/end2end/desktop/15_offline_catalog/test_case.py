"""
The catalog of the projects is kept in the cache folder of the user. When the
server cannot be reached, a project that is already on the computer opens with
the last known role, and its changes go to the server when it is back.
"""

import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, Tuple

import pytest
from git import Actor, Repo

from strictdoc.helpers.file_system import file_open_read_utf8
from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.desktop.fake_gitlab import (
    CATALOG_UNAVAILABLE,
    CLIENT_ID,
    DEVELOPER,
    DISPLAY_NAME,
    GROUP_PATH,
    USERNAME,
    FakeGitLab,
)
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.screens.project_index.screen_project_index import (
    Screen_ProjectIndex,
)

DOCUMENT_TITLE = "Document offline"
SEED_AUTHOR = Actor("Seed", "seed@example.org")

SIGN_IN = '[data-testid="sign-in"]'
SIGNED_IN_USER = '[data-testid="signed-in-user"]'
OPEN_BUTTON = '[data-testid="catalog-project-open"]'
FOLDER_INPUT = '[data-testid="folder-input"]'
FOLDER_SUBMIT = '[data-testid="folder-submit"]'
INDICATOR = '[data-testid="desktop-indicator"]'
LAST_KNOWN = '[data-testid="catalog-last-known"]'
OFFLINE_NOTICE = '[data-testid="offline-notice"]'
WAIT_SECONDS = 30.0
# The queue tries again after a wait that grows up to one minute.
SEND_SECONDS = 120.0


def _create_remote(root: str) -> Tuple[str, str]:
    """
    A bare repository of a project with one document and one requirement. It
    returns the URL of the remote and the path of the bare repository.
    """
    work_path = os.path.join(root, "remote_work")
    os.makedirs(work_path)
    Path(work_path, "doc.sdoc").write_text(
        "[DOCUMENT]\n"
        f"TITLE: {DOCUMENT_TITLE}\n"
        "\n"
        "[REQUIREMENT]\n"
        "UID: REQ-1\n"
        "TITLE: Braking\n"
        "STATEMENT: The system shall brake.\n",
        encoding="utf-8",
    )
    work_repo = Repo.init(work_path, initial_branch="main")
    work_repo.index.add(["doc.sdoc"])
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


def _wait_for(condition: Callable[[], bool], seconds: float, why: str) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, why
        time.sleep(0.5)


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    """
    The application starts twice with the same user folder. The second start
    finds the list of the projects in the cache folder, and the server of the
    catalog does not answer.
    """

    def test_001_with_the_catalog_down_a_cloned_project_opens_and_its_changes_go_later(
        self,
    ) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with tempfile.TemporaryDirectory() as root:
            remote_url, bare_path = _create_remote(root)
            away_path = os.path.join(root, "remote-away.git")
            workspace = os.path.join(root, "workspace")
            os.makedirs(workspace)
            with _create_environment(remote_url) as (fake_gitlab, user_path):
                with self._create_server(
                    test_setup, fake_gitlab, user_path
                ) as test_server:
                    self.open(test_server.get_start_url())
                    self.click(SIGN_IN)
                    self.click(OPEN_BUTTON)
                    self.type(FOLDER_INPUT, workspace)
                    self.click(FOLDER_SUBMIT)
                    self.assert_text(DOCUMENT_TITLE)

                    # The list is in the cache folder, with no secret.
                    cache_text = _read_text(
                        test_server.get_catalog_cache_path()
                    )
                    assert "ISIS" in cache_text
                    assert USERNAME in cache_text
                    keyring_record = _read_record(test_server)
                    assert keyring_record["access_token"] not in cache_text
                    assert keyring_record["refresh_token"] not in cache_text
                    assert "access_token" not in cache_text

                # The catalog does not answer, and the remote is away.
                fake_gitlab.catalog_mode = CATALOG_UNAVAILABLE
                os.rename(bare_path, away_path)

                with self._create_server(
                    test_setup, fake_gitlab, user_path
                ) as test_server:
                    self.open(test_server.get_start_url())
                    self.assert_text(DISPLAY_NAME, SIGNED_IN_USER)
                    self.assert_text("ISIS")
                    self.assert_element(LAST_KNOWN)

                    self.click(OPEN_BUTTON)
                    self.assert_text(DOCUMENT_TITLE)
                    assert fake_gitlab.refused_catalog_count > 0

                    screen_document = Screen_ProjectIndex(
                        self
                    ).do_click_on_first_document()
                    screen_document.assert_on_screen_document()
                    requirement = screen_document.get_node(1)
                    form = requirement.do_open_form_edit_requirement()
                    form.do_fill_in_field_title("Emergency braking")
                    form.do_form_submit()
                    requirement.assert_requirement_title(
                        "Emergency braking", "1"
                    )
                    _wait_for(
                        lambda: _count_commits(workspace) == 2,
                        WAIT_SECONDS,
                        "No commit.",
                    )
                    self.wait_for_element_visible(
                        INDICATOR, timeout=WAIT_SECONDS
                    )
                    assert (
                        self.get_attribute(INDICATOR, "data-state")
                        == "waiting_network"
                    )

                    # The remote is back: the change goes with no action.
                    os.rename(away_path, bare_path)
                    _wait_for(
                        lambda: _count_commits(bare_path) == 2,
                        SEND_SECONDS,
                        "The change was not sent.",
                    )

    def test_002_offline_after_the_end_of_the_token_the_project_opens_with_the_last_role(
        self,
    ) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with tempfile.TemporaryDirectory() as root:
            remote_url, _ = _create_remote(root)
            workspace = os.path.join(root, "workspace")
            os.makedirs(workspace)
            with _create_environment(remote_url) as (fake_gitlab, user_path):
                with self._create_server(
                    test_setup, fake_gitlab, user_path
                ) as test_server:
                    self.open(test_server.get_start_url())
                    self.click(SIGN_IN)
                    self.click(OPEN_BUTTON)
                    self.type(FOLDER_INPUT, workspace)
                    self.click(FOLDER_SUBMIT)
                    self.assert_text(DOCUMENT_TITLE)
                    _end_access_token(test_server)

                fake_gitlab.stop()
                with self._create_server(
                    test_setup, fake_gitlab, user_path
                ) as test_server:
                    self.open(test_server.get_start_url())
                    self._wait_for_element_after_reload(OFFLINE_NOTICE)
                    self.assert_element(LAST_KNOWN)
                    self.assert_element_not_visible(SIGN_IN)

                    self.click(OPEN_BUTTON)
                    self.assert_text(DOCUMENT_TITLE)
                    screen_document = Screen_ProjectIndex(
                        self
                    ).do_click_on_first_document()
                    screen_document.assert_on_screen_document()
                    requirement = screen_document.get_node(1)
                    # The last known role is "author": the form opens, and
                    # the save works.
                    form = requirement.do_open_form_edit_requirement()
                    form.do_fill_in_field_title("Emergency braking")
                    form.do_form_submit()
                    requirement.assert_requirement_title(
                        "Emergency braking", "1"
                    )
                    _wait_for(
                        lambda: _count_commits(workspace) == 2,
                        WAIT_SECONDS,
                        "No commit.",
                    )

    def _wait_for_element_after_reload(self, selector: str) -> None:
        """
        The home screen shows the state of the tokens when the page is made:
        load it again until the element is there.
        """
        deadline = time.monotonic() + WAIT_SECONDS
        while not self.is_element_visible(selector):
            assert time.monotonic() < deadline, f"{selector} did not appear."
            time.sleep(0.5)
            self.refresh_page()

    @staticmethod
    def _create_server(
        test_setup: End2EndTestSetup, fake_gitlab: FakeGitLab, user_path: str
    ) -> DesktopTestServer:
        return DesktopTestServer(
            input_path=test_setup.path_to_sandbox,
            gitlab_url=fake_gitlab.url,
            oauth_client_id=CLIENT_ID,
            gitlab_projects_root=GROUP_PATH,
            user_path=user_path,
        )


@contextmanager
def _create_environment(remote_url: str) -> Iterator[Tuple[FakeGitLab, str]]:
    """The fake GitLab and the user folder that two launches share."""
    with FakeGitLab() as fake_gitlab:
        fake_gitlab.add_project(
            1, "ISIS", remote_url, DEVELOPER, subgroup="satellites"
        )
        with tempfile.TemporaryDirectory() as user_path:
            yield fake_gitlab, user_path


def _read_text(path: str) -> str:
    with file_open_read_utf8(path) as file_:
        return file_.read()


def _read_record(test_server: DesktopTestServer) -> Dict[str, Any]:
    """The record of the tokens in the keyring file of the tests."""
    with file_open_read_utf8(test_server.get_keyring_path()) as file_:
        secrets: Dict[str, str] = json.load(file_)
    records = [
        json.loads(value_)
        for key_, value_ in secrets.items()
        if key_.split("\n")[1].startswith("gitlab/")
    ]
    assert len(records) == 1
    record: Dict[str, Any] = records[0]
    return record


def _end_access_token(test_server: DesktopTestServer) -> None:
    """
    Make the access token of the record end, as if the application had not run
    for hours: the next launch has to renew it.
    """
    with file_open_read_utf8(test_server.get_keyring_path()) as file_:
        secrets: Dict[str, str] = json.load(file_)
    for key_, value_ in secrets.items():
        if key_.split("\n")[1].startswith("gitlab/"):
            record = json.loads(value_)
            record["expires_at"] = time.time() - 60
            secrets[key_] = json.dumps(record)
    Path(test_server.get_keyring_path()).write_text(
        json.dumps(secrets), encoding="utf-8"
    )
