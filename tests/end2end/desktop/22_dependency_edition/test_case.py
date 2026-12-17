"""
A new edition of a dependency in the desktop application.

The project follows the edition B of a document of another project (the
upstream project). When the upstream project publishes the edition C, the
update of the project fetches it, and a banner on every page says how many
parent requirements changed. A publisher moves to C in one click: the links
whose parent changed become suspect, and the change goes to the server of the
project. A reader sees the banner and has no button.

The upstream project is a bare repository that the fake GitLab serves over
HTTP, to read, to the signed-in user only.
"""

import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, Tuple

import pytest
from git import Actor, Repo

from strictdoc.features.desktop.settings import load_settings
from tests.end2end.desktop.desktop_case import DesktopCase
from tests.end2end.desktop.desktop_test_server import DesktopTestServer
from tests.end2end.desktop.fake_gitlab import (
    CLIENT_ID,
    DEVELOPER,
    GROUP_PATH,
    OTHER_GROUPS,
    FakeGitLab,
)
from tests.end2end.end2end_test_setup import End2EndTestSetup
from tests.end2end.helpers.screens.project_index.screen_project_index import (
    Screen_ProjectIndex,
)

DOCUMENT_TITLE = "Software"
SEED_AUTHOR = Actor("Seed", "seed@example.org")
COLLEAGUE = Actor("Colleague", "colleague@example.org")
WAIT_SECONDS = 60.0
UPSTREAM_PROJECT = "satellites/sys"

SIGN_IN = '[data-testid="sign-in"]'
OPEN_BUTTON = '[data-testid="catalog-project-open"]'
FOLDER_INPUT = '[data-testid="folder-input"]'
FOLDER_SUBMIT = '[data-testid="folder-submit"]'
BANNER = '[data-testid="dependency-banner"]'
NOTICE_TEXT = '[data-testid="dependency-notice-text"]'
SWITCH = '[data-testid="dependency-switch-action"]'
SWITCH_REFUSED = '[data-testid="dependency-switch-refused"]'
SUSPECT_ROW = '[data-testid="suspect-row"]'
SUSPECT_BADGE = '[data-testid="suspect-badge"]'

UPSTREAM_DOCUMENT = """[DOCUMENT]
TITLE: System specification
UID: SYS-SPEC

[REQUIREMENT]
UID: REQ-001
TITLE: First
STATEMENT: The system shall work.

[REQUIREMENT]
UID: REQ-002
TITLE: Second
STATEMENT: The system shall stay.
"""
SOFTWARE_DOCUMENT = """[DOCUMENT]
TITLE: Software

[REQUIREMENT]
UID: SW-1
TITLE: First software requirement
STATEMENT: The software shall work.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-001

[REQUIREMENT]
UID: SW-2
TITLE: Second software requirement
STATEMENT: The software shall stay.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-002
"""
DEPENDENCIES = {
    "version": 1,
    "dependencies": [
        {
            "alias": "SYS",
            "project": UPSTREAM_PROJECT,
            "document": "SYS-SPEC",
            "edition": "B",
        }
    ],
}
CONFIGURATION = (
    "from strictdoc.core.project_config import ProjectConfig\n"
    "\n"
    "\n"
    "def create_config() -> ProjectConfig:\n"
    "    return ProjectConfig(\n"
    '        project_title="Software",\n'
    "        suspect_links=True,\n"
    "    )\n"
)
# The words that the user never reads (the tool, and its names for things).
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|merge|"
    r"merged|branch|origin|repository|rebase|tag|tags|sha)\b",
    re.IGNORECASE,
)
# A synchronous request of the page, with its cookie: the status of the answer.
POST_STATUS_SCRIPT = (
    "var request = new XMLHttpRequest();"
    "request.open('POST', arguments[0], false);"
    "request.setRequestHeader('Content-Type',"
    " 'application/x-www-form-urlencoded');"
    "request.send(arguments[1]);"
    "return request.status;"
)


def _create_upstream(root: str, git_root: str) -> Tuple[str, str]:
    """
    The repository of the upstream project, as the fake GitLab serves it, with
    the edition B. It returns the working clone and the bare repository.
    """
    work_path = os.path.join(root, "upstream_work")
    os.makedirs(work_path)
    Path(work_path, "system.sdoc").write_text(
        UPSTREAM_DOCUMENT, encoding="utf-8"
    )
    work_repo = Repo.init(work_path, initial_branch="main")
    work_repo.index.add(["system.sdoc"])
    work_repo.index.commit("Seed", author=SEED_AUTHOR, committer=SEED_AUTHOR)
    work_repo.create_tag("SYS-SPEC/B", message="B")
    work_repo.close()
    bare_path = os.path.join(git_root, GROUP_PATH, *UPSTREAM_PROJECT.split("/"))
    os.makedirs(os.path.dirname(bare_path))
    bare_path += ".git"
    Repo.clone_from(work_path, bare_path, bare=True).close()
    return work_path, bare_path


def _publish_upstream_edition(
    work_path: str, bare_path: str, edition: str, statement: str
) -> None:
    """A colleague changes REQ-001 upstream and names the edition."""
    path = Path(work_path, "system.sdoc")
    text = path.read_text(encoding="utf-8")
    path.write_text(
        re.sub(
            r"(UID: REQ-001\n.*?STATEMENT: )[^\n]*",
            rf"\g<1>{statement}",
            text,
            flags=re.DOTALL,
        ),
        encoding="utf-8",
    )
    repo = Repo(work_path)
    repo.index.add(["system.sdoc"])
    repo.index.commit(
        f"Edition {edition}", author=COLLEAGUE, committer=COLLEAGUE
    )
    repo.create_tag(f"SYS-SPEC/{edition}", message=edition)
    repo.git.push(bare_path, "main", f"refs/tags/SYS-SPEC/{edition}")
    repo.close()


def _create_remote(root: str) -> Tuple[str, str]:
    """The bare repository of the project, that follows B."""
    work_path = os.path.join(root, "remote_work")
    os.makedirs(work_path)
    Path(work_path, "software.sdoc").write_text(
        SOFTWARE_DOCUMENT, encoding="utf-8"
    )
    Path(work_path, "strictdoc_dependencies.json").write_text(
        json.dumps(DEPENDENCIES, indent=2) + "\n", encoding="utf-8"
    )
    Path(work_path, "strictdoc_config.py").write_text(
        CONFIGURATION, encoding="utf-8"
    )
    work_repo = Repo.init(work_path, initial_branch="main")
    work_repo.index.add(
        ["software.sdoc", "strictdoc_dependencies.json", "strictdoc_config.py"]
    )
    work_repo.index.commit("Seed", author=SEED_AUTHOR, committer=SEED_AUTHOR)
    work_repo.close()
    bare_path = os.path.join(root, "remote.git")
    Repo.clone_from(work_path, bare_path, bare=True).close()
    return f"file://{bare_path}", bare_path


def _read_followed_edition(path: str) -> str:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return str(data["dependencies"][0]["edition"])


def _get_last_message(bare_path: str) -> str:
    repo = Repo(bare_path)
    try:
        return str(repo.commit("main").message).strip()
    finally:
        repo.close()


def _wait_for(condition: Callable[[], Any], seconds: float, why: str) -> Any:
    deadline = time.monotonic() + seconds
    while True:
        found = condition()
        if found:
            return found
        assert time.monotonic() < deadline, why
        time.sleep(0.25)


@pytest.mark.skipif(
    sys.platform == "win32", reason="The user folders follow XDG variables."
)
class Test(DesktopCase):
    def test_001_a_new_edition_shows_a_banner_and_the_move_marks_the_suspect_links(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as root:
            work_path, upstream_path = _create_upstream(
                root, os.path.join(root, "git")
            )
            remote_url, remote_path = _create_remote(root)
            workspace = os.path.join(root, "workspace")
            with self._create_server(root, remote_url, "publishers") as (
                test_server,
                fake_gitlab,
            ):
                self._open_project(test_server, workspace)
                # A project that was just cloned is not updated when it
                # opens: the user asks for the update.
                self._update(test_server, fake_gitlab)
                self.refresh()
                self.assert_element_not_present(BANNER)

                # A draft of the next edition: nothing to say.
                _publish_upstream_edition(
                    work_path,
                    upstream_path,
                    "C1",
                    "The system shall work, a draft.",
                )
                self._update(test_server, fake_gitlab)
                self.refresh()
                self.assert_element_not_present(BANNER)

                # The next edition: the banner says what changed.
                _publish_upstream_edition(
                    work_path, upstream_path, "C", "The system shall work well."
                )
                self._update(test_server, fake_gitlab)
                self._wait_for_banner()
                self.assert_text(
                    "New edition C of SYS-SPEC (dependency SYS): 1 parent "
                    "requirement changed.",
                    NOTICE_TEXT,
                )
                visible = self.get_text(BANNER)
                assert BANNED_WORDS.findall(visible) == [], visible

                # The banner is on every page of the project.
                self.open(self._get_origin() + "/suspect_links")
                self.assert_text("No reviewed state yet")
                self._wait_for_banner()
                assert self.get_text(BANNER).count("New edition C") == 1

                self.click(SWITCH)
                self.wait_for_element(SUSPECT_ROW)
                rows = self.find_elements(SUSPECT_ROW)
                assert len(rows) == 1
                assert "SW-1" in rows[0].text, rows[0].text
                assert "SW-2" not in rows[0].text
                self.assert_element_not_present(BANNER)

                self.open(self._get_origin())
                Screen_ProjectIndex(self).do_click_on_first_document()
                self.wait_for_element(SUSPECT_BADGE)
                assert len(self.find_elements(SUSPECT_BADGE)) == 1

                # The file follows C, and the change reaches the server.
                assert (
                    _read_followed_edition(
                        os.path.join(workspace, "strictdoc_dependencies.json")
                    )
                    == "C"
                )
                _wait_for(
                    lambda: (
                        _get_last_message(remote_path)
                        == "feat(doc): follow SYS-SPEC/C for SYS"
                    ),
                    WAIT_SECONDS,
                    "The server of the project did not get the change.",
                )
                self.refresh()
                self.assert_element_not_present(BANNER)

    def test_002_a_reader_sees_the_banner_without_the_move(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            work_path, upstream_path = _create_upstream(
                root, os.path.join(root, "git")
            )
            _publish_upstream_edition(
                work_path, upstream_path, "C", "The system shall work well."
            )
            remote_url, _ = _create_remote(root)
            workspace = os.path.join(root, "workspace")
            with self._create_server(root, remote_url, "readers") as (
                test_server,
                fake_gitlab,
            ):
                self._open_project(test_server, workspace)
                self._update(test_server, fake_gitlab)
                self._wait_for_banner()

                self.assert_text(
                    "New edition C of SYS-SPEC (dependency SYS)", NOTICE_TEXT
                )
                self.assert_element_not_present(SWITCH)
                self.assert_text(
                    "Only a publisher or an administrator of the project "
                    "moves to a new edition.",
                    SWITCH_REFUSED,
                )
                visible = self.get_text(BANNER)
                assert BANNED_WORDS.findall(visible) == [], visible

                # A forged request is refused, and the file stays as it was.
                status = self.execute_script(
                    POST_STATUS_SCRIPT,
                    "/actions/dependencies/next_edition",
                    "alias=SYS&edition=C",
                )
                assert status == 403, status
                assert (
                    _read_followed_edition(
                        os.path.join(workspace, "strictdoc_dependencies.json")
                    )
                    == "B"
                )
                assert fake_gitlab.git_request_count > 0

    # ---- Steps

    @contextmanager
    def _create_server(
        self, root: str, remote_url: str, group: str
    ) -> Iterator[Tuple[DesktopTestServer, FakeGitLab]]:
        """A server of the application, and the user in this Keycloak group."""
        test_setup = End2EndTestSetup(path_to_test_file=__file__)
        with FakeGitLab() as fake_gitlab:
            fake_gitlab.git_root = os.path.join(root, "git")
            fake_gitlab.add_project(
                1, "ISIS", remote_url, DEVELOPER, subgroup="satellites"
            )
            fake_gitlab.keycloak_groups = [
                f"/strictdoc/satellites/isis/{group}",
                *OTHER_GROUPS,
            ]
            with DesktopTestServer(
                input_path=test_setup.path_to_sandbox,
                gitlab_url=fake_gitlab.url,
                oauth_client_id=CLIENT_ID,
                gitlab_projects_root=GROUP_PATH,
            ) as test_server:
                yield test_server, fake_gitlab

    def _open_project(self, server: DesktopTestServer, workspace: str) -> None:
        os.makedirs(workspace)
        self.open(server.get_start_url())
        self.click(SIGN_IN)
        self.click(OPEN_BUTTON)
        self.type(FOLDER_INPUT, workspace)
        self.click(FOLDER_SUBMIT)
        self.assert_text(DOCUMENT_TITLE)
        Screen_ProjectIndex(self).assert_on_screen()

    def _wait_until_quiet(self, fake_gitlab: FakeGitLab) -> None:
        """No request of Git for a while: the update has ended."""
        count = -1
        quiet_since = time.monotonic()
        deadline = time.monotonic() + WAIT_SECONDS
        while time.monotonic() - quiet_since < 3.0:
            assert time.monotonic() < deadline, "The update does not end."
            if fake_gitlab.git_request_count != count:
                count = fake_gitlab.git_request_count
                quiet_since = time.monotonic()
            time.sleep(0.25)

    def _update(
        self, test_server: DesktopTestServer, fake_gitlab: FakeGitLab
    ) -> None:
        """Open the project again, as the user would: it asks for an update."""
        before = fake_gitlab.git_request_count
        self._trigger_update(test_server)
        _wait_for(
            lambda: fake_gitlab.git_request_count > before,
            WAIT_SECONDS,
            "The update did not look at the upstream project.",
        )
        self._wait_until_quiet(fake_gitlab)

    def _wait_for_banner(self) -> None:
        def is_shown() -> bool:
            if self.is_element_present(BANNER):
                return True
            self.refresh()
            return False

        _wait_for(is_shown, WAIT_SECONDS, "The banner does not show.")

    def _get_origin(self) -> str:
        parts = re.match(r"^(https?://[^/]+)", self.get_current_url())
        assert parts is not None
        return parts.group(1)

    def _trigger_update(self, test_server: DesktopTestServer) -> None:
        identifier = next(
            iter(
                load_settings(
                    Path(test_server.get_settings_path())
                ).project_folders
            )
        )
        prefix = f"strictdoc_desktop_session_{test_server.server_port}"
        cookies = "; ".join(
            f"{cookie_['name']}={cookie_['value']}"
            for cookie_ in self.driver.get_cookies()
            if cookie_["name"] == prefix
        )
        assert cookies != "", "The window has no session cookie."
        request = urllib.request.Request(
            f"http://127.0.0.1:{test_server.server_port}/projects/open",
            data=urllib.parse.urlencode({"identifier": identifier}).encode(),
            headers={"Cookie": cookies},
            method="POST",
        )
        opener = urllib.request.build_opener(_NoRedirect())
        try:
            opener.open(request, timeout=30)
        except urllib.error.HTTPError as error:
            assert error.code == 303, error


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any, **__: Any) -> None:
        return None
