import os
import sys
import tempfile
import time
from typing import Dict

import pytest
from git import Actor, Repo
from selenium.webdriver.common.by import By

from strictdoc.features.desktop.workspace import normalize_clone_url
from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_projects import (
    create_remote,
    get_project_folders,
    write_catalog,
)
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.end2end_test_setup import End2EndTestSetup

FOLDER_INPUT = '[data-testid="folder-input"]'
FOLDER_SUBMIT = '[data-testid="folder-submit"]'
FOLDER_MESSAGE = '[data-testid="folder-message"]'
OPENED_MARK = '[data-testid="catalog-project-opened"]'
FORGET_UNSENT = '[data-testid="forget-unsent"]'
FORGET_CONFIRM = '[data-testid="forget-confirm"]'
CHANGE_FOLDER_PAGE = '[data-testid="change-folder"]'
WAIT_SECONDS = 20
ACTOR = Actor("Test", "test@example.org")


def _get_button(project_title: str, test_id: str) -> str:
    return f'[data-name="{project_title.lower()}"] [data-testid="{test_id}"]'


def _get_document_link(document_title: str) -> str:
    return (
        "//*[@data-testid='tree-file-link']"
        f"//*[contains(., '{document_title}')]"
    )


def _commit_file(folder: str, file_name: str, content: str) -> None:
    repo = Repo(folder)
    with open(os.path.join(folder, file_name), "w", encoding="utf-8") as file_:
        file_.write(content)
    repo.index.add([file_name])
    repo.index.commit(f"Add {file_name}", author=ACTOR, committer=ACTOR)
    repo.close()


def _count_commits(folder: str) -> int:
    repo = Repo(folder)
    try:
        return len(list(repo.iter_commits()))
    finally:
        repo.close()


def _wait_for_project_folders(
    user_path: str, expected_folders: Dict[str, str]
) -> None:
    """Wait until the settings keep these folders, and no longer."""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if get_project_folders(user_path) == expected_folders:
            return
        time.sleep(0.1)
    assert get_project_folders(user_path) == expected_folders


class Projects:
    """Two projects with their remote, their folder and the catalog."""

    def __init__(self, root: str) -> None:
        self.root: str = root
        self.user_path: str = os.path.join(root, "user")
        self.catalog_path: str = os.path.join(root, "catalog.json")
        self.remote_urls: Dict[str, str] = {}
        self.folders: Dict[str, str] = {}
        for name_ in ("Alpha", "Beta"):
            self.remote_urls[name_] = create_remote(
                root, name_.lower(), f"Document {name_}"
            )
            self.folders[name_] = os.path.join(root, f"folder_{name_}")
            os.makedirs(self.folders[name_])
        write_catalog(
            self.catalog_path,
            [
                {
                    "identifier": f"demo/{name_.lower()}",
                    "title": name_,
                    "display_path": f"Satellites/{name_}",
                    "clone_url": self.remote_urls[name_],
                }
                for name_ in ("Alpha", "Beta")
            ],
        )


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    """
    The user closes a project, forgets it, or gives it another folder from the
    home screen. No folder and no commit that was not sent is lost.
    """

    def test_001_close_an_open_project(self) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        with tempfile.TemporaryDirectory() as root:
            projects = Projects(root)
            with DesktopTestServer(
                input_path=test_setup.path_to_sandbox,
                fake_catalog_path=projects.catalog_path,
                user_path=projects.user_path,
            ) as test_server:
                self.open(test_server.get_start_url())
                self._open_for_the_first_time(projects, "Alpha")

                self.open(test_server.get_home_url())
                self.assert_element(OPENED_MARK)
                self.click(_get_button("Alpha", "catalog-project-close"))

                self.wait_for_element_absent(OPENED_MARK, timeout=WAIT_SECONDS)
                assert get_project_folders(projects.user_path) == {
                    "demo/alpha": projects.folders["Alpha"]
                }
                # The project opens again, and no folder is asked.
                self.click(_get_button("Alpha", "catalog-project-open"))
                self.assert_element(
                    _get_document_link("Document Alpha"), by=By.XPATH
                )
                assert not self.is_element_present(FOLDER_INPUT)

    def test_002_forget_keeps_the_folder_and_its_changes_not_sent(
        self,
    ) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        with tempfile.TemporaryDirectory() as root:
            projects = Projects(root)
            alpha_folder = projects.folders["Alpha"]
            with DesktopTestServer(
                input_path=test_setup.path_to_sandbox,
                fake_catalog_path=projects.catalog_path,
                user_path=projects.user_path,
            ) as test_server:
                self.open(test_server.get_start_url())
                self._open_for_the_first_time(projects, "Alpha")
                # Nobody is signed in: the commit is not sent.
                _commit_file(
                    alpha_folder, "local.sdoc", "[DOCUMENT]\nTITLE: Local\n"
                )

                self.open(test_server.get_home_url())
                self.click(_get_button("Alpha", "catalog-project-forget"))
                self.assert_element(FORGET_UNSENT)
                self.assert_text(alpha_folder, '[data-testid="forget-folder"]')
                self.click(FORGET_CONFIRM)

                # The home page that follows the action: Alpha is not open.
                self.wait_for_element_present(
                    _get_button("Alpha", "catalog-project-open"),
                    timeout=WAIT_SECONDS,
                )
                _wait_for_project_folders(projects.user_path, {})
                assert os.path.isfile(os.path.join(alpha_folder, "doc.sdoc"))
                assert os.path.isfile(os.path.join(alpha_folder, "local.sdoc"))
                assert _count_commits(alpha_folder) == 2

                # The same folder is taken as it is, with its change.
                self.click(_get_button("Alpha", "catalog-project-open"))
                self.type(FOLDER_INPUT, alpha_folder)
                self.click(FOLDER_SUBMIT)
                self.assert_element(
                    _get_document_link("Document Alpha"), by=By.XPATH
                )
                self.assert_element(_get_document_link("Local"), by=By.XPATH)
                assert _count_commits(alpha_folder) == 2

    def test_003_change_folder_takes_only_a_clone_of_this_project(
        self,
    ) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        with tempfile.TemporaryDirectory() as root:
            projects = Projects(root)
            alpha_folder = projects.folders["Alpha"]
            empty_folder = os.path.join(root, "empty")
            os.makedirs(empty_folder)
            beta_clone = os.path.join(root, "beta_clone")
            Repo.clone_from(projects.remote_urls["Beta"], beta_clone).close()
            files_folder = os.path.join(root, "files")
            os.makedirs(files_folder)
            with open(
                os.path.join(files_folder, "notes.txt"), "w", encoding="utf-8"
            ) as file_:
                file_.write("notes")
            second_clone = os.path.join(root, "alpha_second")
            Repo.clone_from(projects.remote_urls["Alpha"], second_clone).close()
            _commit_file(
                second_clone, "second.sdoc", "[DOCUMENT]\nTITLE: Second clone\n"
            )
            with DesktopTestServer(
                input_path=test_setup.path_to_sandbox,
                fake_catalog_path=projects.catalog_path,
                user_path=projects.user_path,
            ) as test_server:
                self.open(test_server.get_start_url())
                self._open_for_the_first_time(projects, "Alpha")

                self.open(test_server.get_home_url())
                self.click(
                    _get_button("Alpha", "catalog-project-change-folder")
                )
                self.assert_element(CHANGE_FOLDER_PAGE)

                # Every refusal keeps the same page: the test waits for the
                # text of the new message, not for the element.
                self._submit_folder(empty_folder)
                self.assert_text("empty", FOLDER_MESSAGE, timeout=WAIT_SECONDS)

                self._submit_folder(beta_clone)
                self.assert_text(
                    normalize_clone_url(projects.remote_urls["Beta"]),
                    FOLDER_MESSAGE,
                    timeout=WAIT_SECONDS,
                )

                self._submit_folder(files_folder)
                self.assert_text(
                    "does not hold this project",
                    FOLDER_MESSAGE,
                    timeout=WAIT_SECONDS,
                )
                assert get_project_folders(projects.user_path) == {
                    "demo/alpha": alpha_folder
                }

                self._submit_folder(second_clone)
                self.assert_element(
                    _get_document_link("Second clone"), by=By.XPATH
                )
                assert get_project_folders(projects.user_path) == {
                    "demo/alpha": second_clone
                }
                assert os.path.isfile(os.path.join(alpha_folder, "doc.sdoc"))
                assert not os.path.exists(
                    os.path.join(alpha_folder, "second.sdoc")
                )
                self.open(test_server.get_home_url())
                self.wait_for_element_present(OPENED_MARK)
                assert len(self.find_elements(OPENED_MARK)) == 1

    def _open_for_the_first_time(
        self, projects: Projects, project_title: str
    ) -> None:
        self.click(_get_button(project_title, "catalog-project-open"))
        self.type(FOLDER_INPUT, projects.folders[project_title])
        self.click(FOLDER_SUBMIT)
        self.assert_element(
            _get_document_link(f"Document {project_title}"), by=By.XPATH
        )

    def _submit_folder(self, folder: str) -> None:
        self.type(FOLDER_INPUT, folder)
        self.click(FOLDER_SUBMIT)
