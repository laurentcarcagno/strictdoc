"""
The project picker of the sidebar: the user goes from one project to another
without the home screen. The server of the project that is left keeps
running, and an editor that is open blocks the change.
"""

import os
import sys
import tempfile
import time
import urllib.parse
from typing import Any, Dict, List, Optional

import pytest
from selenium.webdriver.common.by import By

from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_projects import create_remote, write_catalog
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.screens.project_index.screen_project_index import (
    Screen_ProjectIndex,
)

FOLDER_INPUT = '[data-testid="folder-input"]'
FOLDER_SUBMIT = '[data-testid="folder-submit"]'
OPENED_MARK = '[data-testid="catalog-project-opened"]'
PICKER = '[data-testid="project-picker"]'
PICKER_NOTICE = '[data-testid="project-picker-notice"]'
WAIT_SECONDS = 20


def _get_button(project_title: str, test_id: str) -> str:
    return f'[data-name="{project_title.lower()}"] [data-testid="{test_id}"]'


def _get_document_link(document_title: str) -> str:
    return (
        "//*[@data-testid='tree-file-link']"
        f"//*[contains(., '{document_title}')]"
    )


class Projects:
    """Three projects with their remote, their folder and the catalog."""

    def __init__(self, root: str) -> None:
        self.root: str = root
        self.user_path: str = os.path.join(root, "user")
        self.catalog_path: str = os.path.join(root, "catalog.json")
        self.remote_urls: Dict[str, str] = {}
        self.folders: Dict[str, str] = {}
        for name_ in ("Alpha", "Beta", "Gamma"):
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
                for name_ in ("Alpha", "Beta", "Gamma")
            ],
        )


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    def test_001_switch_between_open_projects_without_the_home_screen(
        self,
    ) -> None:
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
                self._open_for_the_first_time(projects, "Beta")

                # Gamma was never opened: it is not offered.
                self.wait_for_element_visible(PICKER)
                assert self._get_option_titles() == ["Alpha", "Beta"]
                assert self._get_selected_title() == "Beta"
                beta_port = self._get_port()
                home_port = urllib.parse.urlparse(
                    test_server.get_home_url()
                ).port
                assert beta_port != home_port

                self.select_option_by_text(PICKER, "Alpha")
                self.wait_for_element_present(
                    _get_document_link("Document Alpha"), by=By.XPATH
                )
                assert not self.is_element_present(
                    _get_document_link("Document Beta"), by=By.XPATH
                )
                alpha_port = self._get_port()
                assert alpha_port not in (beta_port, home_port)
                self.wait_for_element_visible(PICKER)
                assert self._get_selected_title() == "Alpha"

                # Beta kept its server: the same port, at once.
                self.select_option_by_text(PICKER, "Beta")
                self.wait_for_element_present(
                    _get_document_link("Document Beta"), by=By.XPATH
                )
                assert self._get_port() == beta_port

                self.open(test_server.get_home_url())
                self.wait_for_element_present(OPENED_MARK)
                assert len(self.find_elements(OPENED_MARK)) == 2

    def test_002_switch_to_a_kept_project_whose_server_is_stopped(self) -> None:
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
                self._open_for_the_first_time(projects, "Beta")

                self.open(test_server.get_home_url())
                self.click(_get_button("Alpha", "catalog-project-close"))
                self.wait_for_element_present(OPENED_MARK)
                deadline = time.monotonic() + WAIT_SECONDS
                while (
                    len(self.find_elements(OPENED_MARK)) != 1
                    and time.monotonic() < deadline
                ):
                    time.sleep(0.1)
                assert len(self.find_elements(OPENED_MARK)) == 1
                self.click(_get_button("Beta", "catalog-project-open"))
                self.wait_for_element_present(
                    _get_document_link("Document Beta"), by=By.XPATH
                )
                self.wait_for_element_visible(PICKER)
                assert self._get_option_titles() == ["Alpha", "Beta"]

                self.select_option_by_text(PICKER, "Alpha")
                # The notice shows the wait, when the page is still there.
                text = self._get_notice_text()
                assert text in (None, "", "Opening the project...")
                self.wait_for_element_present(
                    _get_document_link("Document Alpha"), by=By.XPATH
                )
                assert not self.is_element_present(FOLDER_INPUT)

                self.open(test_server.get_home_url())
                self.wait_for_element_present(OPENED_MARK)
                assert len(self.find_elements(OPENED_MARK)) == 2

    def test_003_switch_is_refused_while_an_editor_is_open(self) -> None:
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
                self._open_for_the_first_time(projects, "Beta")
                beta_port = self._get_port()

                screen_document = Screen_ProjectIndex(
                    self
                ).do_click_on_first_document()
                screen_document.assert_on_screen_document()
                form_config = (
                    screen_document.get_root_node().do_open_form_edit_config()
                )
                assert self._wait_for_editing(True)

                self.wait_for_element_visible(PICKER)
                self.select_option_by_text(PICKER, "Alpha")

                self.wait_for_text_visible(
                    "An editor is open in this project", PICKER_NOTICE
                )
                assert self._get_port() == beta_port
                assert self.is_element_present(
                    '//*[@data-testid="form-cancel-action"]', by=By.XPATH
                )
                assert self._get_selected_title() == "Beta"

                form_config.do_form_cancel()
                assert self._wait_for_editing(False)
                self.select_option_by_text(PICKER, "Alpha")
                self.wait_for_element_present(
                    _get_document_link("Document Alpha"), by=By.XPATH
                )
                assert self._get_port() != beta_port

    def test_004_picker_is_restored_when_the_page_comes_back_from_cache(
        self,
    ) -> None:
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
                self._open_for_the_first_time(projects, "Beta")
                self.wait_for_element_visible(PICKER)

                # The state that a choice leaves in a page that the browser
                # keeps: the picker is disabled and the notice is shown.
                self._dispatch_pageshow(is_persisted=False, is_choosing=True)
                assert self._get_is_picker_disabled()
                self._dispatch_pageshow(is_persisted=True, is_choosing=False)
                assert not self._get_is_picker_disabled()
                assert self._get_selected_title() == "Beta"
                assert not self.is_element_visible(PICKER_NOTICE)

    def _dispatch_pageshow(
        self, *, is_persisted: bool, is_choosing: bool
    ) -> None:
        self.driver.execute_script(
            "const picker = document.querySelector(arguments[0]);"
            "const notice = document.querySelector(arguments[1]);"
            "if (arguments[3]) {"
            "  picker.disabled = true;"
            "  notice.textContent = 'Opening the project...';"
            "  notice.hidden = false;"
            "}"
            "const event = new Event('pageshow');"
            "Object.defineProperty(event, 'persisted', {value: arguments[2]});"
            "window.dispatchEvent(event);",
            PICKER,
            PICKER_NOTICE,
            is_persisted,
            is_choosing,
        )

    def _get_is_picker_disabled(self) -> bool:
        is_disabled: bool = self.driver.execute_script(
            "return document.querySelector(arguments[0]).disabled;", PICKER
        )
        return is_disabled

    def _open_for_the_first_time(
        self, projects: Projects, project_title: str
    ) -> None:
        self.click(_get_button(project_title, "catalog-project-open"))
        self.type(FOLDER_INPUT, projects.folders[project_title])
        self.click(FOLDER_SUBMIT)
        self.assert_element(
            _get_document_link(f"Document {project_title}"), by=By.XPATH
        )

    def _get_option_titles(self) -> List[str]:
        return [
            str(element_.get_attribute("textContent"))
            for element_ in self.find_elements(f"{PICKER} option")
        ]

    def _get_selected_title(self) -> str:
        selected: str = self.driver.execute_script(
            "const picker = document.querySelector(arguments[0]);"
            "return picker.options[picker.selectedIndex].textContent;",
            PICKER,
        )
        return selected

    def _get_port(self) -> Optional[int]:
        return urllib.parse.urlparse(self.get_current_url()).port

    def _get_notice_text(self) -> Optional[str]:
        try:
            text: Optional[str] = self.driver.execute_script(
                "const notice = document.querySelector(arguments[0]);"
                "return notice === null ? null : notice.textContent;",
                PICKER_NOTICE,
            )
            return text
        except Exception:  # noqa: BLE001
            # The page is already changing.
            return None

    def _wait_for_editing(self, expected: bool) -> bool:
        """The application sees (or does not see) an editor in the page."""
        deadline = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < deadline:
            status = self._get_status()
            if status is not None and status.get("editing") is expected:
                return True
            time.sleep(0.25)
        return False

    def _get_status(self) -> Optional[Dict[str, Any]]:
        try:
            status: Optional[Dict[str, Any]] = self.driver.execute_async_script(
                "const done = arguments[arguments.length - 1];"
                "fetch('/__desktop/status', {cache: 'no-store'})"
                "  .then(r => r.json()).then(done).catch(() => done(null));"
            )
            return status
        except Exception:  # noqa: BLE001
            return None
