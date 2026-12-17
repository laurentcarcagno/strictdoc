"""
The knowledge base in the desktop application: the address and the mission are
in the settings, and the identity of every call is the access token of
Keycloak of the person who is signed in.

The MCP server of the base and the server of the model are small servers on the
loopback address of the computer, and the sign-in goes to the fake GitLab and
its Keycloak: no test reaches a real service.
"""

import os
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from typing import List, Optional, Tuple

import pytest
from git import Actor, Repo

from strictdoc.features.desktop.settings import AiServer
from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.desktop.fake_gitlab import (
    CLIENT_ID,
    DISPLAY_NAME,
    GROUP_PATH,
    MAINTAINER,
    FakeGitLab,
)
from tests.end2end.desktop.fake_kb import MISSION, FakeKB
from tests.end2end.desktop.fake_openai import MODEL, FakeOpenAI
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.screens.document.screen_document import (
    Screen_Document,
)
from tests.end2end.helpers.screens.project_index.screen_project_index import (
    Screen_ProjectIndex,
)

DOCUMENT_TITLE = "Heartbeat document"
SEED_AUTHOR = Actor("Seed", "seed@example.org")
CITATION = "ISIS-SYS-IF-249-CNES"
AUTHORS_GROUP = "/strictdoc/satellites/isis/authors"

SIGN_IN = '[data-testid="sign-in"]'
OPEN_BUTTON = '[data-testid="catalog-project-open"]'
FOLDER_INPUT = '[data-testid="folder-input"]'
FOLDER_SUBMIT = '[data-testid="folder-submit"]'
EDITOR = "sdoc-markdown-editor[data-ready=true] .ProseMirror"
BAR = "form sdoc-ai-bar"
BAR_INPUT = BAR + ' [data-testid="ai-bar-input"]'
PANEL = BAR + ' [data-testid="ai-bar-panel"]'


def _create_remote(root: str) -> str:
    """A project of one document."""
    work_path = os.path.join(root, "remote_work")
    os.makedirs(work_path)
    Path(work_path, "strictdoc.toml").write_text(
        '[project]\ntitle = "Knowledge base"\n', encoding="utf-8"
    )
    Path(work_path, "doc.sdoc").write_text(
        "[DOCUMENT]\n"
        "MID: 1d6c2b5f8a9e4e1fb7c3a0d4e5f60a11\n"
        f"TITLE: {DOCUMENT_TITLE}\n"
        "OPTIONS:\n"
        "  ENABLE_MID: True\n"
        "  MARKUP: Markdown\n"
        "\n"
        "[REQUIREMENT]\n"
        "MID: 2e7d3c6a9b0f4f2ac8d4b1e5f6a70b22\n"
        "UID: REQ-1\n"
        "STATEMENT: >>>\n"
        "The OBC shall send the heartbeat packet.\n"
        "<<<\n",
        encoding="utf-8",
    )
    work_repo = Repo.init(work_path, initial_branch="main")
    work_repo.index.add(["doc.sdoc", "strictdoc.toml"])
    work_repo.index.commit("Seed", author=SEED_AUTHOR, committer=SEED_AUTHOR)
    work_repo.close()
    bare_path = os.path.join(root, "remote.git")
    Repo.clone_from(work_path, bare_path, bare=True).close()
    return f"file://{bare_path}"


def _read_files(folder: str, skipped: List[str]) -> List[Tuple[str, bytes]]:
    files: List[Tuple[str, bytes]] = []
    for directory_, _, names_ in os.walk(folder):
        for name_ in names_:
            path = os.path.join(directory_, name_)
            if path not in skipped and os.path.isfile(path):
                files.append((path, Path(path).read_bytes()))
    return files


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    def test_001_an_answer_of_the_base_cites_its_source(self) -> None:
        with tempfile.TemporaryDirectory() as root, ExitStack() as stack:
            openai = stack.enter_context(FakeOpenAI())
            fake_kb = stack.enter_context(FakeKB())
            fake_gitlab, test_server = self._open_project(
                stack, root, openai, kb_url=fake_kb.url
            )

            self._ask_in_the_form("/kb heartbeat")

            self.assert_text(CITATION, PANEL, timeout=40)
            self.assert_text("9.0", PANEL)
            self.assert_text("§3.2", PANEL)
            issued = fake_gitlab.get_keycloak_issued_tokens()
            assert len(issued) > 0
            assert len(fake_kb.requests) > 0
            for request_ in fake_kb.requests:
                authorization = request_["authorization"]
                assert authorization is not None
                assert authorization.startswith("Bearer ")
                assert authorization[len("Bearer ") :] in issued
            # No token in the page, nor in the files of the user but the
            # keyring, which keeps them: not in the settings, not in the
            # audit log.
            source = self.get_page_source()
            assert test_server.user_path is not None
            keyring_path = test_server.get_keyring_path()
            kept = _read_files(test_server.user_path, [keyring_path])
            names = [os.path.basename(path_) for path_, _ in kept]
            assert "settings.json" in names
            assert "llm_audit.jsonl" in names
            for token_ in issued:
                assert token_ not in source
                for path_, content_ in kept:
                    assert token_.encode() not in content_, path_

    def test_002_without_an_address_the_base_is_not_used(self) -> None:
        with tempfile.TemporaryDirectory() as root, ExitStack() as stack:
            openai = stack.enter_context(FakeOpenAI())
            fake_kb = stack.enter_context(FakeKB())
            self._open_project(stack, root, openai, kb_url=None)

            self._ask_in_the_form("/kb heartbeat")

            self.assert_text(
                "This project has no knowledge base.", PANEL, timeout=40
            )
            assert fake_kb.requests == []

    def test_003_a_refused_token_asks_to_sign_in_again(self) -> None:
        with tempfile.TemporaryDirectory() as root, ExitStack() as stack:
            openai = stack.enter_context(FakeOpenAI())
            fake_kb = stack.enter_context(FakeKB())
            fake_gitlab, _ = self._open_project(
                stack, root, openai, kb_url=fake_kb.url
            )
            fake_kb.refuse_status = 401

            self._ask_in_the_form("/kb heartbeat")

            self.assert_text("refused your sign-in", PANEL, timeout=40)
            self.assert_text("Sign in again", PANEL)
            assert len(fake_kb.requests) > 0
            source = self.get_page_source()
            for token_ in fake_gitlab.get_keycloak_issued_tokens():
                assert token_ not in source

    def _open_project(
        self,
        stack: ExitStack,
        root: str,
        openai: FakeOpenAI,
        *,
        kb_url: Optional[str],
    ) -> Tuple[FakeGitLab, DesktopTestServer]:
        """
        Sign in, open the project and its document. The settings name a server
        of the model and, when given, the base: the assistant bar is there.
        """
        remote_url = _create_remote(root)
        workspace = os.path.join(root, "workspace")
        os.makedirs(workspace)
        fake_gitlab = stack.enter_context(FakeGitLab())
        fake_gitlab.keycloak_groups = [AUTHORS_GROUP]
        fake_gitlab.add_project(
            1, "ISIS", remote_url, MAINTAINER, subgroup="satellites"
        )
        user_path = stack.enter_context(tempfile.TemporaryDirectory())
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        test_server = stack.enter_context(
            DesktopTestServer(
                input_path=test_setup.path_to_sandbox,
                gitlab_url=fake_gitlab.url,
                oauth_client_id=CLIENT_ID,
                gitlab_projects_root=GROUP_PATH,
                user_path=user_path,
                kb_url=kb_url,
                kb_mission=MISSION,
                ai_servers=[
                    AiServer.create(
                        name="Company",
                        url=openai.url,
                        is_internal=True,
                        model=MODEL,
                    )
                ],
            )
        )
        self.open(test_server.get_start_url())
        self.click(SIGN_IN)
        self.assert_text(DISPLAY_NAME)
        self.click(OPEN_BUTTON)
        self.type(FOLDER_INPUT, workspace)
        self.click(FOLDER_SUBMIT)
        self.assert_text(DOCUMENT_TITLE)
        Screen_ProjectIndex(self).do_click_on_first_document()
        self.assert_text("The OBC shall send the heartbeat packet.")
        return fake_gitlab, test_server

    def _ask_in_the_form(self, command: str) -> None:
        form = Screen_Document(self).get_node(1).do_open_form_edit_requirement()
        form.assert_on_form()
        self.wait_for_element(EDITOR)
        self.wait_for_element(BAR_INPUT)
        # In the middle of the window, and focused by the script, not by a
        # click: the bar is at the foot of a long form, where the indicator of
        # the application (fixed at the bottom of the window) may cover it.
        self.execute_script(
            "const bar = document.querySelector(arguments[0]);"
            "bar.scrollIntoView({block: 'center'}); bar.focus();",
            BAR_INPUT,
        )
        bar = self.find_element(BAR_INPUT)
        bar.send_keys(command)
        bar.send_keys("\n")
