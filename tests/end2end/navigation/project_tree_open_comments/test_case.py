from selenium.webdriver.common.by import By

from tests.end2end.e2e_case import E2ECase
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.screens.document.screen_document import (
    Screen_Document,
)
from tests.end2end.server import SDocTestServer

LINK_A = '[data-testid="tree-file-link"][title="Document A (a_document.sdoc)"]'
LINK_B = '[data-testid="tree-file-link"][title="Document B (b_document.sdoc)"]'
BADGE = '[data-testid="tree-open-comments"]'
COMMENT_ACTION = '[data-testid="node-comment-action"]'
COMMENT_AUTHOR = '[data-testid="comment-author"]'


class Test(E2ECase):
    """
    The project tree shows the number of open comments of each document: a
    comment without header and a comment with status=open count, a resolved
    one does not. Adding and resolving a comment moves the number without a
    reload of the page, and a reload shows the same number.
    """

    def test(self) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with SDocTestServer(
            input_path=test_setup.path_to_sandbox
        ) as test_server:
            self.open(test_server.get_host_and_port())

            badge_a = f"{LINK_A} {BADGE}"
            self.wait_for_text("2", badge_a)
            assert self.get_attribute(badge_a, "title") == "2 open comments"
            self.wait_for_element_present(LINK_B)
            self.assert_element_not_present(f"{LINK_B} {BADGE}")

            self.click(LINK_A)
            screen_document = Screen_Document(self)
            screen_document.assert_on_screen_document()
            self.execute_script("window.sdocNoReload = 1")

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
            self.type(body, "A new remark.", by=By.XPATH)
            self.click(
                f"{node_xpath}//*[@data-testid='comment-add']", by=By.XPATH
            )
            self.wait_for_element(COMMENT_AUTHOR)
            self.wait_for_text("3", badge_a)
            assert self.execute_script("return window.sdocNoReload") == 1

            self.click(
                f"{node_xpath}//*[@data-testid='comment-resolve']",
                by=By.XPATH,
            )
            self.wait_for_text("2", badge_a)
            assert self.execute_script("return window.sdocNoReload") == 1

            self.refresh()
            self.wait_for_text("2", badge_a)
