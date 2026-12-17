"""
The screen of the dependencies on the web server.

The administrator adds a dependency on a document of another project (its
path is typed: the web server has no catalog), then removes it after the
warning about the relations that stay. Each change stays in the history of the
project. The upstream project is a repository that a server of the loopback
address gives, with a token that no page shows.
"""

import os
import re
import subprocess
import tempfile
from pathlib import Path

from tests.end2end.e2e_case import E2ECase
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.components.tree_context_menu import (
    TreeContextMenu,
)
from tests.end2end.server import SDocTestServer
from tests.unit.strictdoc.features.desktop.git_http_server import (
    GitHttpServer,
)

TOKEN = "made-up-token-of-the-web-test"
MENU_ACTION = "tree-dependencies-action"
SCREEN = '[data-testid="app-screen"]'
EMPTY = '[data-testid="dependency-empty"]'
PROJECT_INPUT = '[data-testid="dependency-project-input"]'
DOCUMENT_INPUT = '[data-testid="dependency-document-input"]'
ALIAS_INPUT = '[data-testid="dependency-alias-input"]'
EDITIONS_ACTION = '[data-testid="dependency-editions-action"]'
EDITION_OPTION = '[data-testid="dependency-edition-option"]'
FETCH_ACTION = '[data-testid="dependency-fetch-action"]'
READY_MESSAGE = '[data-testid="dependency-ready-message"]'
ADD_ACTION = '[data-testid="dependency-add-action"]'
DONE_MESSAGE = '[data-testid="dependency-done-message"]'
SYS_ROW = '[data-testid="dependency-row"][data-alias="SYS"]'
SYS_ROW_STATE = f'{SYS_ROW} [data-testid="dependency-row-state"]'
REMOVE_ACTION = f'{SYS_ROW} [data-testid="dependency-remove-action"]'
REFERENCE = '[data-testid="dependency-reference"]'
REMOVE_CONFIRM = '[data-testid="dependency-remove-confirm-action"]'
UPSTREAM_DOCUMENT = """[DOCUMENT]
TITLE: System specification
UID: SYS-SPEC

[REQUIREMENT]
UID: REQ-001
TITLE: First
STATEMENT: The system shall work.
"""


def git(cwd: str, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@t", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def create_upstream(root: str) -> str:
    """
    The repository grp/Sat/SYS of the server, with the edition B of SYS-SPEC.
    It returns the folder that the server gives.
    """
    served = os.path.join(root, "served")
    bare = os.path.join(served, "grp", "Sat", "SYS.git")
    work = os.path.join(root, "work")
    os.makedirs(os.path.dirname(bare))
    os.makedirs(work)
    git(root, "init", "-q", "--bare", bare)
    git(work, "init", "-q", "-b", "main")
    Path(work, "system.sdoc").write_text(UPSTREAM_DOCUMENT, encoding="utf8")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "Edition B")
    git(work, "tag", "-a", "-m", "B", "SYS-SPEC/B")
    git(work, "push", "-q", bare, "main", "refs/tags/SYS-SPEC/B")
    return served


class Test(E2ECase):
    def test(self) -> None:
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        sandbox = test_setup.path_to_sandbox
        with tempfile.TemporaryDirectory() as root:
            server = GitHttpServer(Path(create_upstream(root)), "oauth2", TOKEN)
            server.start()
            os.environ["E2E_DEPENDENCY_SERVER"] = server.url
            os.environ["E2E_DEPENDENCY_TOKEN"] = TOKEN
            # The configuration of the project is a Python file. Without
            # the cache prefix that "invoke" sets, the server would write a
            # __pycache__ in the project, and the checks that the project is
            # clean would see it.
            saved_bytecode = os.environ.get("PYTHONDONTWRITEBYTECODE")
            os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
            try:
                # The project is a repository, as a project of the web server.
                git(sandbox, "init", "-q", "-b", "main")
                git(sandbox, "add", "-A")
                git(sandbox, "commit", "-q", "-m", "init")
                with SDocTestServer(input_path=sandbox) as test_server:
                    self._run(test_server, sandbox, server.url)
            finally:
                os.environ.pop("E2E_DEPENDENCY_SERVER", None)
                os.environ.pop("E2E_DEPENDENCY_TOKEN", None)
                if saved_bytecode is None:
                    os.environ.pop("PYTHONDONTWRITEBYTECODE", None)
                else:
                    os.environ["PYTHONDONTWRITEBYTECODE"] = saved_bytecode
                server.stop()

    def _run(
        self, test_server: SDocTestServer, sandbox: str, server_url: str
    ) -> None:
        commits = int(git(sandbox, "rev-list", "--count", "HEAD"))
        self.open(test_server.get_host_and_port())
        TreeContextMenu(self).do_click_action(MENU_ACTION)
        self.wait_for_element(EMPTY)
        self.assert_text("This project has no dependency.", EMPTY)

        # The path of the project is typed: the web server has no catalog.
        self.type(PROJECT_INPUT, "Sat/SYS")
        self.type(DOCUMENT_INPUT, "SYS-SPEC")
        self.click(EDITIONS_ACTION)
        self.wait_for_element(EDITION_OPTION)
        assert self.get_attribute(ALIAS_INPUT, "value") == "SYS"
        assert self.find_element(EDITION_OPTION).is_selected()
        self._assert_no_secret(server_url)

        self.click(FETCH_ACTION)
        self.wait_for_element(READY_MESSAGE)
        self.assert_text(
            "The edition B of SYS-SPEC is on this computer.", READY_MESSAGE
        )
        self._assert_no_secret(server_url)
        self.click(ADD_ACTION)

        self.wait_for_element(DONE_MESSAGE)
        self.assert_text("The dependency SYS is added.", DONE_MESSAGE)
        self.assert_text("Loaded", SYS_ROW_STATE)
        self._assert_no_secret(server_url)
        assert git(sandbox, "log", "-1", "--format=%s") == (
            "feat(doc): depend on SYS-SPEC/B as SYS"
        )
        assert int(git(sandbox, "rev-list", "--count", "HEAD")) == commits + 1
        assert git(sandbox, "status", "--porcelain") == ""

        self.click(REMOVE_ACTION)
        self.wait_for_element(REFERENCE)
        self.assert_text("SW-001 → SYS:REQ-001 (Parent)", REFERENCE)
        self._assert_no_secret(server_url)
        self.click(REMOVE_CONFIRM)

        self.wait_for_element(DONE_MESSAGE)
        self.assert_text("The dependency SYS is removed.", DONE_MESSAGE)
        self.assert_text("This project has no dependency.", EMPTY)
        assert git(sandbox, "log", "-1", "--format=%s") == (
            "feat(doc): drop the dependency SYS"
        )
        assert int(git(sandbox, "rev-list", "--count", "HEAD")) == commits + 2
        assert git(sandbox, "status", "--porcelain") == ""

    def _assert_no_secret(self, server_url: str) -> None:
        source = self.get_page_source()
        assert TOKEN not in source
        assert server_url not in source
        assert re.search(r"oauth2", source) is None
