import os
import sys
import tempfile

import pytest

from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_projects import create_remote
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.desktop.fake_gitlab import (
    CLIENT_ID,
    DEVELOPER,
    DISPLAY_NAME,
    GROUP_PATH,
    OTHER_GROUPS,
    FakeGitLab,
)
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.screens.project_index.screen_project_index import (
    Screen_ProjectIndex,
)

DOCUMENT_TITLE = "Document of GitLab"

SIGN_IN = '[data-testid="sign-in"]'
SIGN_IN_REQUIRED = '[data-testid="catalog-sign-in-required"]'
SIGNED_IN_USER = '[data-testid="signed-in-user"]'
KEYCLOAK_SIGN_IN = '[data-testid="fake-keycloak-sign-in"]'
PROJECT = '[data-testid="catalog-project"]'
PROJECT_TITLE = ".catalog__project_title"
PROJECT_ROLE = ".catalog__project_role"
OPEN_BUTTON = '[data-testid="catalog-project-open"]'
FOLDER_INPUT = '[data-testid="folder-input"]'
FOLDER_SUBMIT = '[data-testid="folder-submit"]'
EDIT_ACTION = '[data-testid="node-edit-action"]'


def _create_folder(root: str) -> str:
    """An empty folder, for the clone of the project."""
    folder = os.path.join(root, "workspace")
    os.makedirs(folder)
    return folder


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    """
    The role in a project comes from the groups of the Keycloak token, and a
    project is listed only when GitLab lists it and a group names it. The
    sign-in goes from GitLab to Keycloak with no page more when the user has
    a session at Keycloak, and shows its page once when not.
    """

    def test_001_a_reader_of_keycloak_sees_the_actions_of_an_author_disabled(
        self,
    ) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with tempfile.TemporaryDirectory() as root:
            remote_url = create_remote(root, "remote", DOCUMENT_TITLE)
            with FakeGitLab() as fake_gitlab:
                # Developer in GitLab, reader in Keycloak: the group decides.
                fake_gitlab.add_project(
                    1, "ISIS", remote_url, DEVELOPER, subgroup="satellites"
                )
                fake_gitlab.keycloak_groups = [
                    "/strictdoc/satellites/isis/readers",
                    *OTHER_GROUPS,
                ]
                with self._create_server(
                    test_setup, fake_gitlab
                ) as test_server:
                    self.open(test_server.get_start_url())
                    self.assert_element(SIGN_IN_REQUIRED)
                    self.click(SIGN_IN)
                    self.assert_text(DISPLAY_NAME, SIGNED_IN_USER)

                    self.assert_text("ISIS", PROJECT_TITLE)
                    self.assert_text("READER", PROJECT_ROLE)
                    # Keycloak was asked once, silently, and showed no page.
                    (request,) = fake_gitlab.keycloak_authorization_requests
                    assert request["prompt"] == "none"
                    assert fake_gitlab.keycloak_login_page_count == 0

                    self.click(OPEN_BUTTON)
                    self.type(FOLDER_INPUT, _create_folder(root))
                    self.click(FOLDER_SUBMIT)
                    self.assert_text(DOCUMENT_TITLE)
                    screen_document = Screen_ProjectIndex(
                        self
                    ).do_click_on_first_document()
                    screen_document.assert_on_screen_document()

                    self.wait_for_element_present(
                        f'{EDIT_ACTION}[aria-disabled="true"]'
                    )
                    assert (
                        self.get_attribute(
                            EDIT_ACTION, "title", hard_fail=False
                        )
                        == "Needs the author role"
                    )

    def test_002_without_a_keycloak_session_the_sign_in_page_comes_once(
        self,
    ) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with tempfile.TemporaryDirectory() as root:
            remote_url = create_remote(root, "remote", DOCUMENT_TITLE)
            with FakeGitLab() as fake_gitlab:
                fake_gitlab.add_project(
                    1, "ISIS", remote_url, DEVELOPER, subgroup="satellites"
                )
                fake_gitlab.keycloak_has_session = False
                fake_gitlab.keycloak_groups = [
                    "/strictdoc/satellites/isis/authors",
                    *OTHER_GROUPS,
                ]
                with self._create_server(
                    test_setup, fake_gitlab
                ) as test_server:
                    self.open(test_server.get_start_url())
                    self.click(SIGN_IN)

                    # The silent request found no session: the page of
                    # Keycloak, once.
                    self.click(KEYCLOAK_SIGN_IN)
                    self.assert_text(DISPLAY_NAME, SIGNED_IN_USER)
                    self.assert_text("AUTHOR", PROJECT_ROLE)
                    assert fake_gitlab.keycloak_login_page_count == 1

    def test_003_a_project_without_a_group_is_not_listed(self) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with tempfile.TemporaryDirectory() as root:
            remote_url = create_remote(root, "remote", DOCUMENT_TITLE)
            with FakeGitLab() as fake_gitlab:
                fake_gitlab.add_project(
                    1, "ISIS", remote_url, DEVELOPER, subgroup="satellites"
                )
                fake_gitlab.add_project(
                    2, "Orion", remote_url, DEVELOPER, subgroup="satellites"
                )
                fake_gitlab.keycloak_groups = [
                    "/strictdoc/satellites/isis/authors",
                    *OTHER_GROUPS,
                ]
                with self._create_server(
                    test_setup, fake_gitlab
                ) as test_server:
                    self.open(test_server.get_start_url())
                    self.click(SIGN_IN)
                    self.assert_text("ISIS", PROJECT_TITLE)
                    assert len(self.find_elements(PROJECT)) == 1
                    self.assert_text_not_visible("Orion", ".catalog")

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
