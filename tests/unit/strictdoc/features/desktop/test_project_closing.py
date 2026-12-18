import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Iterator, List, Optional

import pytest
from git import Actor, Repo

from strictdoc.features.desktop.git_access import GitAccess
from strictdoc.features.desktop.project_closing import (
    close_project,
    read_folder_work,
)
from strictdoc.features.desktop.project_gate import (
    ProjectGate,
    get_project_gate,
)
from strictdoc.features.desktop.project_runtime import get_project_runtime
from strictdoc.features.desktop.project_servers import ProjectServerManager
from strictdoc.features.i18n import i18n

IDENTIFIER = "demo/isis"
ACTOR = Actor("Test", "test@example.org")


class FakeProjectServer:
    def __init__(self, folder: str) -> None:
        self.folder: str = folder
        self.is_running: bool = False
        self.is_bootstrapped: bool = False
        self.start_url: str = "http://127.0.0.1:5999/__desktop/start?code=abc"
        self.direct_url: str = "http://127.0.0.1:5999/"
        # True when a request that reaches the gate while the server stops
        # gets its answer (uvicorn waits for it, up to its delay).
        self.was_waiting_request_answered: bool = False
        # A request that already waits when the server stops, started by the
        # test. Without it, the server starts one in stop().
        self.waiting_request_answer: Optional[threading.Event] = None
        # The seconds that a save from the window before the stop keeps the
        # gate for its commit. Zero: no such save. The stop does not wait for
        # that commit, and it starts no request of its own: such a request
        # would wait for the gate, and so for the commit.
        self.window_commit_seconds: float = 0.0
        self.window_commit: Optional[threading.Thread] = None
        self.has_window_commit_ended: threading.Event = threading.Event()

    def set_bootstrap_listener(self, listener: Any) -> None:
        del listener

    def start(self) -> None:
        self.is_running = True

    def wait_until_ready(self) -> None:
        pass

    def stop(self) -> None:
        gate = get_project_gate(self.folder)
        if self.window_commit_seconds > 0.0:
            self._start_window_commit(gate)
        is_answered = self.waiting_request_answer
        request: Optional[threading.Thread] = None
        if self.window_commit_seconds > 0.0:
            is_answered = threading.Event()
            is_answered.set()
        elif is_answered is None:
            is_answered = threading.Event()

            def run_request() -> None:
                if gate.acquire(timeout=3.0):
                    gate.release()
                    is_answered.set()

            request = threading.Thread(target=run_request)
            request.start()
        assert is_answered is not None
        self.was_waiting_request_answered = is_answered.wait(timeout=2.0)
        self.is_running = False
        # The server does not end before its requests do.
        if request is not None:
            request.join()

    def _start_window_commit(self, gate: ProjectGate) -> None:
        # The commit of a save that started before the stop: it holds the
        # gate, and the stop does not wait for it.
        has_gate = threading.Event()

        def run_commit() -> None:
            assert gate.acquire(timeout=3.0)
            has_gate.set()
            time.sleep(self.window_commit_seconds)
            self.has_window_commit_ended.set()
            gate.release()

        self.window_commit = threading.Thread(target=run_commit)
        self.window_commit.start()
        assert has_gate.wait(timeout=3.0)


class Setup:
    def __init__(self, tmp_path: Path) -> None:
        self.folder: Path = tmp_path / "clone"
        self.servers: List[FakeProjectServer] = []
        work_path = tmp_path / "work"
        work_path.mkdir()
        (work_path / "doc.sdoc").write_text("[DOCUMENT]\nTITLE: Doc\n")
        work_repo = Repo.init(work_path)
        work_repo.index.add(["doc.sdoc"])
        work_repo.index.commit("Add", author=ACTOR, committer=ACTOR)
        work_repo.close()
        bare_path = tmp_path / "remote.git"
        Repo.clone_from(str(work_path), str(bare_path), bare=True).close()
        Repo.clone_from(f"file://{bare_path}", str(self.folder)).close()
        self.manager: ProjectServerManager = ProjectServerManager(
            server_factory=self._create_server,
            updater=self._update,
            settings_path=tmp_path / "settings.json",
            eviction_delay_seconds=0,
        )

    def commit_locally(self, name: str) -> None:
        (self.folder / name).write_text(name)
        repo = Repo(self.folder)
        repo.index.add([name])
        repo.index.commit(f"Add {name}", author=ACTOR, committer=ACTOR)
        repo.close()

    def open_project(self) -> None:
        self.manager.open(IDENTIFIER, str(self.folder), is_update_needed=False)

    def _update(self, folder: str) -> bool:
        del folder
        return False

    def _create_server(
        self, folder: str, identity: object = None
    ) -> FakeProjectServer:
        del identity
        server = FakeProjectServer(folder)
        self.servers.append(server)
        return server


@pytest.fixture(name="setup")
def fixture_setup(tmp_path: Path) -> Iterator[Setup]:
    setup = Setup(tmp_path)
    yield setup
    setup.manager.stop_all()


@pytest.fixture(name="restore_language", autouse=True)
def fixture_restore_language() -> Iterator[None]:
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


def test_001_work_of_a_missing_folder_is_empty(tmp_path: Path) -> None:
    work = read_folder_work(str(tmp_path / "missing"), GitAccess())

    assert not work.is_present
    assert work.unsent_count == 0
    assert not work.is_choice_waiting
    assert not work.is_editing


def test_002_work_counts_the_changes_not_sent(setup: Setup) -> None:
    assert read_folder_work(str(setup.folder), GitAccess()).unsent_count == 0
    setup.commit_locally("first.txt")
    setup.commit_locally("second.txt")

    work = read_folder_work(str(setup.folder), GitAccess())

    assert work.is_present
    assert work.unsent_count == 2
    assert not work.is_choice_waiting


def test_003_work_sees_a_choice_that_waits(setup: Setup) -> None:
    (setup.folder / ".git" / "MERGE_HEAD").write_text("0" * 40 + "\n")

    work = read_folder_work(str(setup.folder), GitAccess())

    assert work.is_choice_waiting


def test_004_work_sees_an_open_editor(setup: Setup) -> None:
    leases = get_project_runtime(str(setup.folder)).leases
    leases.renew("page-1")
    try:
        assert read_folder_work(str(setup.folder), GitAccess()).is_editing
    finally:
        leases.release("page-1")

    assert not read_folder_work(str(setup.folder), GitAccess()).is_editing


def test_005_close_refuses_while_an_editor_is_open(setup: Setup) -> None:
    setup.open_project()
    leases = get_project_runtime(str(setup.folder)).leases
    leases.renew("page-1")
    try:
        refusal = close_project(setup.manager, IDENTIFIER, str(setup.folder))
    finally:
        leases.release("page-1")

    assert refusal is not None
    assert "An editor is open" in refusal
    assert setup.servers[0].is_running
    assert IDENTIFIER in setup.manager.get_open_identifiers()


def test_006_close_refuses_while_the_gate_is_held(setup: Setup) -> None:
    setup.open_project()
    gate = get_project_gate(str(setup.folder))
    assert gate.acquire(timeout=1.0)
    try:
        refusal = close_project(
            setup.manager,
            IDENTIFIER,
            str(setup.folder),
            gate_timeout_seconds=0.1,
        )
    finally:
        gate.release()

    assert refusal is not None
    assert "saving or updating" in refusal
    assert setup.servers[0].is_running
    assert IDENTIFIER in setup.manager.get_open_identifiers()
    assert gate.try_acquire()
    gate.release()


def test_006b_close_refuses_when_an_editor_opens_while_it_waits_for_the_gate(
    setup: Setup,
) -> None:
    setup.open_project()
    leases = get_project_runtime(str(setup.folder)).leases
    gate = get_project_gate(str(setup.folder))
    assert gate.acquire(timeout=1.0)

    def open_editor_then_free_the_gate() -> None:
        time.sleep(0.2)
        leases.renew("page-1")
        gate.release()

    thread = threading.Thread(target=open_editor_then_free_the_gate)
    thread.start()
    try:
        refusal = close_project(
            setup.manager,
            IDENTIFIER,
            str(setup.folder),
            gate_timeout_seconds=10.0,
        )
    finally:
        thread.join()
        leases.release("page-1")

    assert refusal is not None
    assert "An editor is open" in refusal
    assert setup.servers[0].is_running
    assert IDENTIFIER in setup.manager.get_open_identifiers()
    assert gate.try_acquire()
    gate.release()


def test_007_close_stops_the_server_and_keeps_the_folder(
    setup: Setup,
) -> None:
    setup.commit_locally("local.txt")
    setup.open_project()

    refusal = close_project(setup.manager, IDENTIFIER, str(setup.folder))

    assert refusal is None
    assert not setup.servers[0].is_running
    assert IDENTIFIER not in setup.manager.get_open_identifiers()
    assert os.path.isfile(setup.folder / "local.txt")
    assert read_folder_work(str(setup.folder), GitAccess()).unsent_count == 1
    # The gate is free again.
    gate = get_project_gate(str(setup.folder))
    assert gate.try_acquire()
    gate.release()


def test_007b_close_does_not_hold_the_gate_while_the_server_stops(
    setup: Setup,
) -> None:
    setup.open_project()

    refusal = close_project(setup.manager, IDENTIFIER, str(setup.folder))

    assert refusal is None
    assert not setup.servers[0].is_running
    # A write request that waits for the gate ends: the stop would otherwise
    # wait for it until the delay of the server, and cancel it.
    assert setup.servers[0].was_waiting_request_answered
    gate = get_project_gate(str(setup.folder))
    assert gate.try_acquire()
    gate.release()


def test_007c_close_returns_after_the_commit_that_started_before_the_stop(
    setup: Setup,
) -> None:
    setup.open_project()
    server = setup.servers[0]
    server.window_commit_seconds = 0.3

    refusal = close_project(setup.manager, IDENTIFIER, str(setup.folder))

    assert refusal is None
    assert not server.is_running
    # The caller forgets the folder after this: no commit ends later.
    assert server.has_window_commit_ended.is_set()
    gate = get_project_gate(str(setup.folder))
    assert gate.try_acquire()
    gate.release()
    assert server.window_commit is not None
    server.window_commit.join()


def test_007d_a_request_that_waits_while_close_holds_the_gate_is_answered(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup.open_project()
    server = setup.servers[0]
    leases = get_project_runtime(str(setup.folder)).leases
    gate = get_project_gate(str(setup.folder))
    is_answered = threading.Event()
    server.waiting_request_answer = is_answered
    requests: List[threading.Thread] = []
    is_editing = leases.is_editing
    check_count: List[int] = []

    def run_request() -> None:
        if gate.acquire(timeout=3.0):
            gate.release()
            is_answered.set()

    def is_editing_and_start_a_request() -> bool:
        check_count.append(1)
        # The second check runs with the gate held by close_project: a
        # request arrives and waits for the gate.
        if len(check_count) == 2:
            request = threading.Thread(target=run_request)
            request.start()
            requests.append(request)
            time.sleep(0.2)
            assert not is_answered.is_set()
        return is_editing()

    monkeypatch.setattr(leases, "is_editing", is_editing_and_start_a_request)

    refusal = close_project(setup.manager, IDENTIFIER, str(setup.folder))

    for request_ in requests:
        request_.join()
    assert refusal is None
    assert len(requests) == 1
    assert not server.is_running
    # The request got the gate when the check ended, before the stop ended.
    assert server.was_waiting_request_answered
    assert gate.try_acquire()
    gate.release()


def test_007e_close_keeps_the_project_closed_when_a_save_does_not_end(
    setup: Setup, caplog: pytest.LogCaptureFixture
) -> None:
    setup.open_project()
    server = setup.servers[0]
    server.window_commit_seconds = 0.5

    with caplog.at_level(logging.WARNING):
        refusal = close_project(
            setup.manager,
            IDENTIFIER,
            str(setup.folder),
            gate_timeout_seconds=0.1,
        )

    assert refusal is None
    assert not server.is_running
    assert IDENTIFIER not in setup.manager.get_open_identifiers()
    assert "still holds the gate" in caplog.text
    assert server.window_commit is not None
    server.window_commit.join()


def test_008_close_of_a_project_that_does_not_run_does_nothing(
    setup: Setup,
) -> None:
    leases = get_project_runtime(str(setup.folder)).leases
    leases.renew("page-1")
    try:
        refusal = close_project(setup.manager, IDENTIFIER, str(setup.folder))
    finally:
        leases.release("page-1")

    assert refusal is None
    assert setup.servers == []


def test_009_close_of_a_stopped_project_waits_for_the_commit_in_progress(
    setup: Setup,
) -> None:
    # The application stopped the server to keep fewer servers. A save that
    # ended its request after the stop still commits, and the caller forgets
    # the folder after the close: the close waits for that commit.
    setup.open_project()
    setup.manager.stop_project(IDENTIFIER)
    gate = get_project_gate(str(setup.folder))
    assert gate.acquire(timeout=1.0)
    is_closed = threading.Event()
    results: List[Optional[str]] = []

    def close() -> None:
        results.append(
            close_project(setup.manager, IDENTIFIER, str(setup.folder))
        )
        is_closed.set()

    closing = threading.Thread(target=close)
    closing.start()
    try:
        assert not is_closed.wait(0.3)
    finally:
        gate.release()
    assert is_closed.wait(5.0)
    closing.join()
    assert results == [None]


def test_010_close_of_a_stopped_project_gives_up_when_a_save_does_not_end(
    setup: Setup, caplog: pytest.LogCaptureFixture
) -> None:
    setup.open_project()
    setup.manager.stop_project(IDENTIFIER)
    gate = get_project_gate(str(setup.folder))
    assert gate.acquire(timeout=1.0)

    try:
        with caplog.at_level(logging.WARNING):
            refusal = close_project(
                setup.manager,
                IDENTIFIER,
                str(setup.folder),
                gate_timeout_seconds=0.1,
            )
    finally:
        gate.release()

    assert refusal is None
    assert "still holds the gate" in caplog.text
