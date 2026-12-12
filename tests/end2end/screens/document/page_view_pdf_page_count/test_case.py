import glob
import os
import shutil
import time

from pypdf import PdfReader

from tests.end2end.conftest import DOWNLOADED_FILES_PATH, test_environment
from tests.end2end.e2e_case import E2ECase
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.screens.project_index.screen_project_index import (
    Screen_ProjectIndex,
)
from tests.end2end.server import SDocTestServer

# Pages of the PDF made by html2pdf4doc for each reference document. The last
# page of each PDF is filled between 30 % and 70 %, so that a small change of
# the text measures does not move the count.
EXPECTED_PAGES = {
    "Reference requirements": 9,
    "Reference text": 6,
    # The project forces a page break before each CHAPTER node.
    "Reference forced breaks": 5,
}

# Measures of the PDF page (html2pdf4doc 0.0.35, default options kept by
# features/html2pdf/templates/features/html2pdf/index.jinja): left and right
# margins of 21 mm on a sheet of 210 mm, text of 16 px on 25.6 px.
SHEET_WIDTH_MM = 210
SIDE_MARGIN_MM = 21
FONT_SIZE = "16px"
LINE_HEIGHT = "25.6px"

COUNT_SHEETS = "return document.querySelectorAll('.sdoc-page-sheet').length"
MEASURES = """
const probe = document.createElement('div');
probe.style.cssText = 'position:absolute;width:100mm;height:0';
document.body.append(probe);
const mm = probe.getBoundingClientRect().width / 100;
probe.remove();
const content = document.querySelector('[data-viewtype="document"] .content');
const style = getComputedStyle(content);
const node = getComputedStyle(document.querySelector('sdoc-node-content'));
return {
  left: parseFloat(style.paddingLeft) / mm,
  right: parseFloat(style.paddingRight) / mm,
  width: content.offsetWidth / mm,
  fontSize: node.fontSize,
  lineHeight: node.lineHeight,
};
"""


class Test(E2ECase):
    def test(self) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        shutil.rmtree(DOWNLOADED_FILES_PATH, ignore_errors=True)

        with SDocTestServer(
            input_path=test_setup.path_to_sandbox
        ) as test_server:
            try:
                for title_, expected_pages_ in EXPECTED_PAGES.items():
                    self.open(test_server.get_host_and_port())
                    screen_project_index = Screen_ProjectIndex(self)
                    screen_project_index.assert_on_screen()
                    screen_document = screen_project_index.do_click_on_the_document_with_title(
                        title_
                    )
                    self.click("[data-testid='page-view-one']")

                    sheets = self._count_sheets_when_stable()

                    measures = self.execute_script(MEASURES)
                    assert abs(measures["left"] - SIDE_MARGIN_MM) < 0.5, (
                        measures
                    )
                    assert abs(measures["right"] - SIDE_MARGIN_MM) < 0.5, (
                        measures
                    )
                    assert abs(measures["width"] - SHEET_WIDTH_MM) < 0.5, (
                        measures
                    )
                    assert measures["fontSize"] == FONT_SIZE, measures
                    assert measures["lineHeight"] == LINE_HEIGHT, measures

                    path_to_pdf = os.path.join(
                        DOWNLOADED_FILES_PATH, f"{title_}.pdf"
                    )
                    screen_document.do_export_pdf()
                    self._wait_for_download(path_to_pdf)

                    pdf_pages = len(PdfReader(path_to_pdf).pages)
                    assert sheets == pdf_pages == expected_pages_, (
                        title_,
                        sheets,
                        pdf_pages,
                    )
            finally:
                # The choice of the view stays in the local storage of the
                # session: the next tests would open in the page view.
                self.clear_local_storage()

    def _count_sheets_when_stable(self) -> int:
        self.execute_async_script(
            "const done = arguments[arguments.length - 1];"
            "document.fonts.ready.then(() => done(true));"
        )
        previous = -1
        deadline = time.time() + 10
        while time.time() < deadline:
            self.sleep(0.5)
            current = self.execute_script(COUNT_SHEETS)
            if current == previous:
                return current
            previous = current
        return previous

    @staticmethod
    def _wait_for_download(path_to_pdf: str) -> None:
        deadline = (
            time.time() + test_environment.download_file_timeout_seconds * 3
        )
        size = -1
        while time.time() < deadline:
            time.sleep(0.5)
            partial = glob.glob(
                os.path.join(DOWNLOADED_FILES_PATH, "*.crdownload")
            )
            if len(partial) == 0 and os.path.exists(path_to_pdf):
                new_size = os.path.getsize(path_to_pdf)
                if new_size == size and new_size > 0:
                    return
                size = new_size
        raise AssertionError(f"Not downloaded: {path_to_pdf}")
