import os

from tests.end2end.e2e_case import E2ECase
from tests.end2end.exporter import SDocTestHTMLExporter
from tests.end2end.helpers.screens.document.screen_document import (
    Screen_Document,
)

path_to_this_test_file_folder = os.path.dirname(os.path.abspath(__file__))


class Test(E2ECase):
    def test_copy_stable_link(self):
        with SDocTestHTMLExporter(
            input_path=path_to_this_test_file_folder
        ) as exporter:
            target = "ROOT-1"

            # open the project index with the target UID reference
            self.open(
                exporter.get_output_path_as_uri()
                + "copy_stable_link/input/index.html?a="
                + target
            )

            screen_document = Screen_Document(self)
            screen_document.assert_on_screen("document")

            self.wait_for_ready_state_complete()

            # move mouse to hover over target, so that button becomes visible
            screen_document.test_case.hover_on_element(
                f'//sdoc-field-content[sdoc-autogen[text()="{target}"]]'
            )

            # now click on the target's copy_stable_link button
            screen_document.test_case.click_xpath(
                f'//div[@class="copy_stable_link-button" and @data-path="../../#{target}"]'
            )

            # the stable link is read from the clipboard
            assert (
                self.paste_text()
                == exporter.get_output_path_as_uri() + "index.html?a=" + target
            )
