"""
A page of a project writes only into its own project.

The browser shares the cookie of the current project between its windows. The
window of alpha edits a requirement while another window opens beta: the
cookie then names beta. The page of alpha must not write into beta.
"""

import os

from strictdoc.helpers.file_system import file_open_read_bytes
from tests.end2end.e2e_case import E2ECase
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.screens.document.screen_document import (
    Screen_Document,
)
from tests.end2end.projects.projects_test_server import ProjectsTestServer

MESSAGE = "This page belongs to another project; reload it."
NOTICE = '[data-testid="project-mismatch-notice"]'
PROJECT_META = 'meta[name="sdoc-project"]'
SUBMIT = '//*[@data-testid="form-submit-action"]'

INSERT_FORM = """
const form = document.createElement("form");
form.method = "post";
form.action = "/actions/project_index/create_document";
for (const [name, value] of [
  ["document_title", "Mixed"],
  ["document_path", "mixed.sdoc"],
]) {
  const field = document.createElement("input");
  field.type = "hidden";
  field.name = name;
  field.value = value;
  form.appendChild(field);
}
const button = document.createElement("button");
button.type = "submit";
button.id = "native-form-button";
button.textContent = "Create";
form.appendChild(button);
document.body.appendChild(form);
"""


class Test(E2ECase):
    def test(self):
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        path_to_alpha = os.path.join(
            test_setup.path_to_sandbox, "data", "alpha", "alpha_doc.sdoc"
        )
        path_to_beta = os.path.join(
            test_setup.path_to_sandbox, "data", "beta", "beta_doc.sdoc"
        )
        path_to_mixed = os.path.join(
            test_setup.path_to_sandbox, "data", "beta", "mixed.sdoc"
        )
        alpha_before = _read_bytes(path_to_alpha)
        beta_before = _read_bytes(path_to_beta)

        with ProjectsTestServer(
            input_path=test_setup.path_to_sandbox
        ) as test_server:
            base = test_server.get_host_and_port()
            try:
                #
                # Window 0: the page of alpha, with an open edit form.
                #
                self.open(
                    f"{base}/_projects/select/alpha?next=/alpha/alpha_doc.html"
                )
                screen_document = Screen_Document(self)
                screen_document.assert_on_screen_document()
                self.assert_text("Alpha spec")
                assert (
                    self.execute_script(
                        "return document.querySelector("
                        f"'{PROJECT_META}').content;"
                    )
                    == "alpha"
                )
                edit_form = screen_document.get_node(
                    1
                ).do_open_form_edit_requirement()
                edit_form.assert_on_form()
                edit_form.do_fill_in_field_statement("Changed by alpha.")

                #
                # Window 1: beta becomes the current project.
                #
                self.open_new_window()
                self.open(
                    f"{base}/_projects/select/beta?next=/beta/beta_doc.html"
                )
                self.assert_text("Beta spec")

                #
                # Window 0: the form of alpha is refused.
                #
                self.switch_to_window(0)
                self.click(SUBMIT, by="xpath")
                self.assert_element(NOTICE)
                self.assert_text(MESSAGE, NOTICE)

                #
                # A form that the browser sends itself is refused too.
                #
                self.execute_script(
                    f"document.querySelector('{NOTICE}').remove();"
                )
                self.execute_script(INSERT_FORM)
                self.click("#native-form-button")
                self.assert_text(MESSAGE)
            finally:
                if len(self.driver.window_handles) > 1:
                    self.switch_to_window(1)
                    self.driver.close()
                self.switch_to_window(0)

        assert _read_bytes(path_to_alpha) == alpha_before
        assert _read_bytes(path_to_beta) == beta_before
        assert not os.path.exists(path_to_mixed)
        assert not os.path.exists(
            os.path.join(
                test_setup.path_to_sandbox, "data", "alpha", "mixed.sdoc"
            )
        )


def _read_bytes(path: str) -> bytes:
    with file_open_read_bytes(path) as file_:
        return file_.read()
