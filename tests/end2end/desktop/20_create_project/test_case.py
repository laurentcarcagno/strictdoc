"""
A platform administrator creates a project from the home screen: the form,
the groups to create in Keycloak, the permission of the server, the folder, the
project on the server and its first content. Another user does not see the
creation, and a failure leaves the folder and the server as the screen says.
"""

import os
import re
import sys
import tempfile
import time
from typing import Callable, List

import pytest
from git import Repo

from strictdoc.helpers.file_system import file_open_read_bytes
from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_projects import (
    create_remote,
    get_project_folders,
)
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.desktop.fake_gitlab import (
    CLIENT_ID,
    CREATE_MISSING_REPOSITORY,
    DEVELOPER,
    DISPLAY_NAME,
    GROUP_PATH,
    OTHER_GROUPS,
    FakeGitLab,
)
from tests.end2end.end2end_test_setup import End2EndTestSetup

PLATFORM_ADMINS = "/strictdoc/_platform/admins"
PATH = "Satellites/ISIS-SRS"
FULL_PATH = f"{GROUP_PATH}/{PATH}"
TITLE = "ISIS software"
GROUPS = [
    f"/strictdoc/{PATH}/{suffix_}"
    for suffix_ in ("readers", "reviewers", "authors", "publishers", "admins")
]
WAIT_SECONDS = 40.0
# The queue tries again after a wait that grows up to one minute.
SEND_SECONDS = 120.0
# The words that the user never reads (the tool, and its names for things).
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|merge|"
    r"merged|branch|origin|repository|rebase|tag|tags|sha)\b",
    re.IGNORECASE,
)

SIGN_IN = '[data-testid="sign-in"]'
SIGNED_IN_USER = '[data-testid="signed-in-user"]'
CREATE_BUTTON = '[data-testid="create-project"]'
PATH_FIELD = '[data-testid="creation-path"]'
TITLE_FIELD = '[data-testid="creation-title"]'
FOLDER_FIELD = '[data-testid="creation-folder"]'
CHECK_BUTTON = '[data-testid="creation-check"]'
MESSAGE = '[data-testid="creation-message"]'
GROUP = '[data-testid="creation-group"]'
CONFIRM_BUTTON = '[data-testid="creation-confirm"]'
DONE = '[data-testid="creation-done"]'
OPEN_BUTTON = '[data-testid="creation-open"]'
UNSENT_MARK = '[data-testid="catalog-project-unsent"]'
MESSAGE_TEXT = '[data-testid="message-text"]'
PROJECT_TITLE = ".catalog__project_title"


def _wait_for(condition: Callable[[], bool], seconds: float, why: str) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, why
        time.sleep(0.5)


def _get_heads(bare_path: str) -> List[str]:
    repo = Repo(bare_path)
    try:
        return [head_.name for head_ in repo.heads]
    finally:
        repo.close()


def _get_head_commit(path: str) -> str:
    repo = Repo(path)
    try:
        return str(repo.head.commit.hexsha)
    finally:
        repo.close()


def _get_tracked_files(bare_path: str) -> List[str]:
    repo = Repo(bare_path)
    try:
        return sorted(repo.git.ls_tree("-r", "--name-only", "main").split("\n"))
    finally:
        repo.close()


def _assert_not_in_files(
    roots: List[str], files: List[str], secrets: List[str]
) -> None:
    """None of the secrets is in a file of the folders or in the files."""
    paths = list(files)
    for root_ in roots:
        for folder_, _, names_ in os.walk(root_):
            paths.extend(os.path.join(folder_, name_) for name_ in names_)
    for path_ in paths:
        if os.path.islink(path_) or not os.path.isfile(path_):
            continue
        with file_open_read_bytes(path_) as file_:
            content = file_.read()
        for secret_ in secrets:
            assert secret_.encode("ascii") not in content, path_


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    """
    The creation follows the groups of the Keycloak token: only the group of
    the platform administrators offers it, and the server refuses it to any
    other.
    """

    def test_001_a_platform_administrator_creates_a_project(self) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with FakeGitLab() as fake_gitlab, tempfile.TemporaryDirectory() as root:
            fake_gitlab.repositories_root = os.path.join(root, "server")
            os.makedirs(fake_gitlab.repositories_root)
            fake_gitlab.keycloak_groups = [PLATFORM_ADMINS, *OTHER_GROUPS]
            folder = os.path.join(root, "isis")
            with self._create_server(test_setup, fake_gitlab) as test_server:
                self.open(test_server.get_start_url())
                self.click(SIGN_IN)
                self.assert_text(DISPLAY_NAME, SIGNED_IN_USER)
                self._check_wording("the home screen")

                self.click(CREATE_BUTTON)
                self._check_wording("the form")
                self.type(PATH_FIELD, PATH)
                self.type(TITLE_FIELD, TITLE)
                self.type(FOLDER_FIELD, folder)
                self.click(CHECK_BUTTON)

                # The groups to create come before anything is created.
                self.assert_element(CONFIRM_BUTTON)
                assert [
                    element_.text for element_ in self.find_elements(GROUP)
                ] == GROUPS
                self._check_wording("the summary")
                assert fake_gitlab.created_project_paths == []
                assert not os.path.exists(folder)

                self.click(CONFIRM_BUTTON)
                self.assert_element(DONE, timeout=WAIT_SECONDS)
                self.assert_text(
                    f"The project {PATH} is created and its first content "
                    "is sent.",
                    DONE,
                )
                assert [
                    element_.text for element_ in self.find_elements(GROUP)
                ] == GROUPS
                self._check_wording("the end")

                # The server has the project, with the skeleton of
                # "strictdoc new" on "main".
                assert fake_gitlab.created_project_paths == [FULL_PATH]
                bare_path = os.path.join(
                    root, "server", FULL_PATH.replace("/", os.sep) + ".git"
                )
                assert _get_heads(bare_path) == ["main"]
                assert _get_tracked_files(bare_path) == [
                    "docs/high_level_requirements.md",
                    "docs/low_level_requirements.md",
                    "strictdoc_config.py",
                ]
                assert _get_head_commit(bare_path) == _get_head_commit(folder)
                # The application keeps the folder under the project.
                project_id = str(
                    next(
                        id_
                        for id_, project_ in fake_gitlab.projects.items()
                        if project_["path_with_namespace"] == FULL_PATH
                    )
                )
                assert test_server.user_path is not None
                assert get_project_folders(test_server.user_path) == {
                    project_id: folder
                }

                # The project opens without a question about the folder.
                self.click(OPEN_BUTTON)
                self.assert_text("High-Level Requirements")

                # The token of the creation is revoked and written nowhere.
                tokens = list(fake_gitlab.creation_tokens)
                assert len(tokens) > 0
                assert set(tokens) <= set(fake_gitlab.revoked_tokens)
                _assert_not_in_files(
                    [test_server.user_path, folder],
                    [test_server.path_to_out_log, test_server.path_to_err_log],
                    list(fake_gitlab.revoked_tokens),
                )

    def test_002_another_user_cannot_create(self) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with tempfile.TemporaryDirectory() as root:
            remote_url = create_remote(root, "remote", "Document of ISIS")
            with FakeGitLab() as fake_gitlab:
                fake_gitlab.add_project(
                    1, "ISIS", remote_url, DEVELOPER, subgroup="satellites"
                )
                fake_gitlab.keycloak_groups = [
                    "/strictdoc/satellites/isis/admins",
                    *OTHER_GROUPS,
                ]
                with self._create_server(
                    test_setup, fake_gitlab
                ) as test_server:
                    self.open(test_server.get_start_url())
                    self.click(SIGN_IN)
                    self.assert_text("ISIS", PROJECT_TITLE)
                    self.assert_element_not_present(CREATE_BUTTON)

                    self.open(test_server.get_home_url() + "projects/create")
                    self.assert_text(
                        "Only the administrators of the platform create "
                        "projects.",
                        MESSAGE_TEXT,
                    )
                    assert fake_gitlab.creation_tokens == []
                    assert fake_gitlab.created_group_paths == []
                    assert fake_gitlab.created_project_paths == []

    def test_003_a_taken_path_is_refused_and_nothing_is_created(self) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with tempfile.TemporaryDirectory() as root:
            remote_url = create_remote(root, "remote", "Document of ISIS")
            with FakeGitLab() as fake_gitlab:
                fake_gitlab.add_project(
                    1, "ISIS-SRS", remote_url, DEVELOPER, subgroup="satellites"
                )
                fake_gitlab.keycloak_groups = [PLATFORM_ADMINS, *OTHER_GROUPS]
                folder = os.path.join(root, "isis")
                with self._create_server(test_setup, fake_gitlab) as server:
                    self.open(server.get_start_url())
                    self.click(SIGN_IN)
                    self.click(CREATE_BUTTON)
                    self.type(PATH_FIELD, PATH)
                    self.type(TITLE_FIELD, TITLE)
                    self.type(FOLDER_FIELD, folder)
                    self.click(CHECK_BUTTON)

                    self.assert_text(
                        f"A project already has the path {PATH}.", MESSAGE
                    )
                    self.assert_element_not_present(CONFIRM_BUTTON)
                    assert not os.path.exists(folder)
                    assert fake_gitlab.created_group_paths == []
                    assert fake_gitlab.created_project_paths == []
                    assert fake_gitlab.creation_tokens == []

    def test_004_the_first_content_leaves_once_the_server_accepts_it(
        self,
    ) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with FakeGitLab() as fake_gitlab, tempfile.TemporaryDirectory() as root:
            fake_gitlab.repositories_root = os.path.join(root, "server")
            os.makedirs(fake_gitlab.repositories_root)
            fake_gitlab.keycloak_groups = [PLATFORM_ADMINS, *OTHER_GROUPS]
            # The project is made, but its repository is not there yet.
            fake_gitlab.creation_mode = CREATE_MISSING_REPOSITORY
            folder = os.path.join(root, "isis")
            with self._create_server(test_setup, fake_gitlab) as test_server:
                self.open(test_server.get_start_url())
                self.click(SIGN_IN)
                self.click(CREATE_BUTTON)
                self.type(PATH_FIELD, PATH)
                self.type(TITLE_FIELD, TITLE)
                self.type(FOLDER_FIELD, folder)
                self.click(CHECK_BUTTON)
                self.click(CONFIRM_BUTTON)

                self.assert_element(DONE, timeout=WAIT_SECONDS)
                self.assert_text("its first content is not sent yet", DONE)
                assert [
                    element_.text for element_ in self.find_elements(GROUP)
                ] == GROUPS
                # Nothing was removed: the folder keeps the first content.
                assert os.path.isdir(os.path.join(folder, ".git"))
                self.open(test_server.get_home_url())
                self.assert_element(UNSENT_MARK)

                # The server is back: the content goes with no action.
                fake_gitlab.create_missing_repositories()
                bare_path = os.path.join(
                    root, "server", FULL_PATH.replace("/", os.sep) + ".git"
                )
                _wait_for(
                    lambda: (
                        _get_heads(bare_path) == ["main"]
                        and _get_head_commit(bare_path)
                        == _get_head_commit(folder)
                    ),
                    SEND_SECONDS,
                    "The first content did not leave.",
                )

    def _check_wording(self, where: str) -> None:
        """The page names neither the tool nor its words."""
        text = self.get_text("body")
        words = BANNED_WORDS.findall(text)
        assert words == [], f"{where}: {words} in:\n{text}"

    @staticmethod
    def _create_server(
        test_setup: End2EndTestSetup, fake_gitlab: FakeGitLab
    ) -> DesktopTestServer:
        return DesktopTestServer(
            input_path=test_setup.path_to_sandbox,
            gitlab_url=fake_gitlab.url,
            oauth_client_id=CLIENT_ID,
            gitlab_projects_root=GROUP_PATH,
        )
