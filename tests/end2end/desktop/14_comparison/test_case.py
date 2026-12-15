"""
The application compares the published versions: the last version on the
left and the current state on the right, with the changes that are not sent
yet. The lists offer the editions of the document and the old versions of
the project. Any other value in the address gets a message of the user, and
no page shows a word of Git.
"""

import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Tuple

import pytest
from git import Actor, Repo

from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.end2end_test_setup import End2EndTestSetup

SEED_AUTHOR = Actor("Seed", "seed@example.org")

# A synchronous request of the page, with its cookie: the status of the answer.
GET_STATUS_SCRIPT = (
    "var request = new XMLHttpRequest();"
    "request.open('GET', arguments[0], false);"
    "request.send();"
    "return request.status;"
)
GET_VALUE_SCRIPT = "return document.querySelector(arguments[0]).value;"
GET_TEXT_SCRIPT = "return document.body.innerText;"

LEFT_FIELD = '[data-testid="diff-screen-field-lhs"]'
RIGHT_FIELD = '[data-testid="diff-screen-field-rhs"]'
COMPARE_LINK = '[data-testid="project-tree-link-diff"]'
SUBMIT_BUTTON = 'sdoc-form[diff] [data-testid="form-submit-action"]'
DIFF_TAB = ".sdoc-tab-list a:first-child"
CHANGELOG_TAB = '[data-testid="diff-screen-tab-changelog"]'

# The words that the user never reads (the tool, and its names for things).
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|merge|"
    r"merged|branch|origin|repository|rebase|tag|tags|sha|head|revision|"
    r"revisions)\b",
    re.IGNORECASE,
)


def _create_project(
    root: str, source: str, *, is_published: bool, has_edition: bool = False
) -> Tuple[str, str]:
    """
    A copy of the project in a repository: the document, then (when a version
    is published) the version A1, then a change of REQ-1 that is not saved
    in a commit. With an edition, the document has the UID DOC and, after A1,
    a commit with the subject of a merge that changes REQ-2, tagged DOC/A1.
    It returns the folder of the project and the identifier of the commit.
    """
    folder = str(Path(root) / "project")
    shutil.copytree(source, folder)
    document = Path(folder, "doc.sdoc")
    if has_edition:
        document.write_text(
            document.read_text(encoding="utf-8").replace(
                "TITLE: Document of the comparison\n",
                "TITLE: Document of the comparison\nUID: DOC\n",
            ),
            encoding="utf-8",
        )
    repository = Repo.init(folder, initial_branch="main")
    writer = repository.config_writer()
    writer.set_value("user", "name", "Seed")
    writer.set_value("user", "email", "seed@example.org")
    writer.release()
    repository.git.add("-A")
    repository.index.commit("Seed", author=SEED_AUTHOR, committer=SEED_AUTHOR)
    commit = str(repository.head.commit.hexsha)
    if is_published:
        repository.create_tag("A1", message="Version A1")
        if has_edition:
            document.write_text(
                document.read_text(encoding="utf-8").replace(
                    "shall steer.", "shall steer well."
                ),
                encoding="utf-8",
            )
            repository.git.add("-A")
            repository.index.commit(
                "Merge origin/main into main",
                author=SEED_AUTHOR,
                committer=SEED_AUTHOR,
            )
            repository.create_tag("DOC/A1", message="Edition A1")
        document.write_text(
            document.read_text(encoding="utf-8").replace(
                "shall brake.", "shall brake hard."
            ),
            encoding="utf-8",
        )
    repository.close()
    return folder, commit


def _list_tags(folder: str) -> str:
    repository = Repo(folder)
    tags = str(
        repository.git.for_each_ref(
            "refs/tags", "--format=%(refname) %(objectname)"
        )
    )
    repository.close()
    return tags


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    def test_001_the_last_version_is_compared_with_the_current_state(
        self,
    ) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with tempfile.TemporaryDirectory() as root:
            folder, commit = _create_project(
                root, test_setup.path_to_sandbox, is_published=True
            )
            with DesktopTestServer(
                input_path=folder, project_path=folder
            ) as test_server:
                self.open(test_server.get_start_url())
                self.assert_text("Document of the comparison")
                base_url = test_server.get_start_url().split("/__desktop")[0]

                # The link of the bar leads to the comparison.
                self.js_click(COMPARE_LINK)
                self.assert_element(LEFT_FIELD)
                # The last version is on the left, the current state on the
                # right, and the result is shown at once.
                assert self.execute_script(GET_VALUE_SCRIPT, LEFT_FIELD) == "A1"
                assert (
                    self.execute_script(GET_VALUE_SCRIPT, RIGHT_FIELD)
                    == "current"
                )
                self.assert_element("turbo-frame#diff_result .diff")
                # The document that changed is marked on both sides, and its
                # items show the change that is not saved.
                self.assert_element_present('.diff details[modified="left"]')
                self.assert_element_present('.diff details[modified="right"]')
                self.click("#diff_right_open")
                self.assert_text("hard", ".diff_column[right]")
                self._assert_no_word_of_git()

                # The journal of the changes names the versions.
                self.click(CHANGELOG_TAB)
                self.assert_text("COMPARED VERSIONS")
                self.assert_text("Version A1", "turbo-frame#diff_result")
                self.assert_text("Current state", "turbo-frame#diff_result")
                self._assert_no_word_of_git()

                # An address with an identifier of a commit gets a message.
                address = (
                    "/diff?left_revision="
                    f"{commit}&right_revision=current&tab=diff"
                )
                for path_ in (
                    address,
                    address.replace("/diff", "/diff_result"),
                ):
                    status = self.execute_script(GET_STATUS_SCRIPT, path_)
                    assert status == 422, (path_, status)
                self.open(base_url + address)
                self.assert_text("Choose published versions of the project")
                assert commit not in self.get_page_source()
                self._assert_no_word_of_git()

    def test_002_a_project_without_a_version_invites_to_publish_one(
        self,
    ) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with tempfile.TemporaryDirectory() as root:
            folder, _ = _create_project(
                root, test_setup.path_to_sandbox, is_published=False
            )
            with DesktopTestServer(
                input_path=folder, project_path=folder
            ) as test_server:
                self.open(test_server.get_start_url())
                self.assert_text("Document of the comparison")

                self.js_click(COMPARE_LINK)

                self.assert_text("No version has been published yet")
                self.assert_element_absent("turbo-frame#diff_result .diff")
                self._assert_no_word_of_git()

    def test_003_the_editions_of_the_document_are_compared(self) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)

        with tempfile.TemporaryDirectory() as root:
            folder, _ = _create_project(
                root,
                test_setup.path_to_sandbox,
                is_published=True,
                has_edition=True,
            )
            tags_before = _list_tags(folder)
            with DesktopTestServer(
                input_path=folder, project_path=folder
            ) as test_server:
                self.open(test_server.get_start_url())
                self.assert_text("Document of the comparison")

                self.js_click(COMPARE_LINK)
                self.assert_element(LEFT_FIELD)
                # The edition of the document is on the left, in the group of
                # the document, and the old version is in its own group.
                assert (
                    self.execute_script(GET_VALUE_SCRIPT, LEFT_FIELD)
                    == "DOC/A1"
                )
                assert (
                    self.execute_script(GET_VALUE_SCRIPT, RIGHT_FIELD)
                    == "current"
                )
                self.assert_element_present(
                    'optgroup[label="Document of the comparison (DOC)"] '
                    'option[value="DOC/A1"]'
                )
                self.assert_element_present(
                    'optgroup[label="Versions of the project (old)"] '
                    'option[value="A1"]'
                )
                self.assert_element("turbo-frame#diff_result .diff")
                self.click("#diff_right_open")
                self.assert_text("hard", ".diff_column[right]")
                self._assert_no_word_of_git()

                # The journal of the changes names the edition.
                self.click(CHANGELOG_TAB)
                self.assert_text("COMPARED VERSIONS")
                self.assert_text("Version A1 of DOC", "turbo-frame#diff_result")
                self.assert_text("Current state", "turbo-frame#diff_result")
                self._assert_no_word_of_git()

                # An old version is compared with the edition, on the tab of
                # the differences.
                self.click(DIFF_TAB)
                self.assert_element(LEFT_FIELD)
                self.select_option_by_value(LEFT_FIELD, "A1")
                self.select_option_by_value(RIGHT_FIELD, "DOC/A1")
                self.click(SUBMIT_BUTTON)
                self.assert_element_present(".diff details[modified]")
                assert self.execute_script(GET_VALUE_SCRIPT, LEFT_FIELD) == "A1"
                assert (
                    self.execute_script(GET_VALUE_SCRIPT, RIGHT_FIELD)
                    == "DOC/A1"
                )
                self.click("#diff_right_open")
                self.assert_text("well", ".diff_column[right]")
                self._assert_no_word_of_git()

            # The comparison made no reference and moved none.
            assert _list_tags(folder) == tags_before

    def _assert_no_word_of_git(self) -> None:
        text = self.execute_script(GET_TEXT_SCRIPT)
        found = BANNED_WORDS.search(text)
        assert found is None, found
        source = self.get_page_source()
        assert "HEAD+" not in source
        assert "HEAD%2B" not in source
