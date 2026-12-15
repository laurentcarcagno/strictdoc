"""
The synchronization of a project of the desktop application: the update, the
merge that is made alone, the merge that waits for the user, the files that
are not documents, the roles, and the timers.
"""

import json
import os
import re
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict, Iterator, List, Optional, Set

import pytest
from git import Actor, GitCommandError, Repo
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Route
from starlette.testclient import TestClient

from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.comments.model import Comment, format_comment
from strictdoc.features.desktop import (
    project_servers,
    project_sync,
    workspace,
)
from strictdoc.features.desktop.git_access import (
    BYTECODE_BLOCK_BEGIN,
    BYTECODE_BLOCK_END,
    BYTECODE_EXCLUDE_PATTERN,
    EXCLUDE_BLOCK_BEGIN,
    EXCLUDE_BLOCK_END,
    DesktopGitService,
    GitAccess,
)
from strictdoc.features.desktop.last_update import (
    LastUpdate,
    mark_viewed,
    read_last_update,
    remember_update,
)
from strictdoc.features.desktop.local_server import (
    LocalServer,
    create_desktop_project_config,
    create_project_application,
)
from strictdoc.features.desktop.permissions import (
    can_abandon,
    can_publish,
    can_resolve,
    can_update,
    get_route_role_overrides,
)
from strictdoc.features.desktop.project_gate import (
    CONFLICT_HEADER,
    ProjectGate,
    ProjectGateMiddleware,
    get_project_gate,
)
from strictdoc.features.desktop.project_runtime import (
    ProjectRuntime,
    get_project_runtime,
)
from strictdoc.features.desktop.project_servers import ProjectServerManager
from strictdoc.features.desktop.project_status import (
    STATUS_PATH,
    ProjectStatus,
    SendState,
    get_project_status,
)
from strictdoc.features.desktop.project_sync import (
    SyncOutcome,
    get_merge_key,
    get_update_blocked_text,
    synchronize_project,
)
from strictdoc.features.desktop.settings import (
    DesktopSettings,
    load_settings,
    save_settings,
)
from strictdoc.features.desktop.workspace import (
    UpdateDeferredError,
    WorkspaceError,
    pull_project,
)
from strictdoc.features.git_config.git_service import Author
from strictdoc.features.git_sync import sync_service
from strictdoc.features.git_sync.merge3 import Region, conflict_indexes
from strictdoc.features.i18n import i18n
from strictdoc.features.roles.comment_guard import (
    CommitGuard,
    create_comment_guard,
    create_document_reader,
    create_document_rewriter,
)
from strictdoc.features.roles.enforcement import RoleMiddleware
from strictdoc.features.roles.principal import Principal
from strictdoc.features.roles.route_roles import ROUTE_ROLES

SEED = Actor("Seed", "seed@example.org")
COLLEAGUE = Actor("Colleague", "colleague@example.org")
AUTHOR = Author("Jeanne Dupont", "jeanne@example.org")
AUTHOR_ACTOR = Actor("Jeanne Dupont", "jeanne@example.org")
DOCUMENT_MID = "1d6c2b5f8a9e4e1fb7c3a0d4e5f60a11"
DOCUMENT = (
    f"[DOCUMENT]\nMID: {DOCUMENT_MID}\nTITLE: Doc\n"
    "OPTIONS:\n  ENABLE_MID: True\n\n"
    "[REQUIREMENT]\nMID: 2e7d3c6a9b0f4f2ac8d4b1e5f6a70b22\nUID: REQ-1\n"
    "STATEMENT: The system shall brake.\n\n"
    "[REQUIREMENT]\nMID: 3f8e4d7bac104a3bd9e5c2f6a7b81c33\nUID: REQ-2\n"
    "STATEMENT: The system shall steer.\n"
)
FORBIDDEN_WORDS = (
    "git",
    "gitlab",
    "commit",
    "push",
    "pull",
    "branch",
    "merge",
    "rebase",
    "fatal",
    "origin",
    "repository",
    "fetch",
)


@pytest.fixture(name="restore_language", autouse=True)
def fixture_restore_language() -> Any:
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


def _wait_for(condition: Callable[[], Any], seconds: float = 20.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


class FakeQueue:
    def __init__(self) -> None:
        self.notified: List[str] = []

    def get_status(self, folder: str) -> ProjectStatus:
        del folder
        return ProjectStatus(SendState.IDLE)

    def notify(self, folder: str) -> None:
        self.notified.append(folder)


class Project:
    """A server, a clone that is the project, and the clone of a colleague."""

    def __init__(self, root: Path) -> None:
        work = root / "work"
        work.mkdir()
        (work / "doc.sdoc").write_text(DOCUMENT, encoding="utf-8")
        repo = Repo.init(work, initial_branch="main")
        repo.index.add(["doc.sdoc"])
        repo.index.commit("Seed", author=SEED, committer=SEED)
        repo.close()
        self.bare = root / "remote.git"
        Repo.clone_from(str(work), str(self.bare), bare=True).close()
        self.folder = root / "project"
        Repo.clone_from(str(self.bare), str(self.folder)).close()
        self.root = root
        self.runtime = ProjectRuntime()
        self.gate = ProjectGate()
        self.queue = FakeQueue()
        self.rebuilt: List[str] = []
        self.runtime.rebuild_and_notify = lambda: self.rebuilt.append("rebuilt")
        self.inhibited: List[str] = []
        self.runtime.inhibit_change = self.inhibited.append

    def colleague_sends(self, files: Dict[str, Any]) -> None:
        """The colleague writes these files (text or bytes) and sends them."""
        path = self.root / f"colleague-{time.monotonic_ns()}"
        repo = Repo.clone_from(str(self.bare), str(path))
        for name_, content_ in files.items():
            target = path / name_
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content_, bytes):
                target.write_bytes(content_)
            else:
                target.write_text(content_, encoding="utf-8")
        repo.index.add(list(files))
        repo.index.commit("Change", author=COLLEAGUE, committer=COLLEAGUE)
        repo.git.push("origin", "main")
        repo.close()

    def change_statement(self, old: str, new: str, who: Actor) -> None:
        """The user changes a sentence and commits it here (not sent)."""
        document = self.folder / "doc.sdoc"
        document.write_text(
            document.read_text(encoding="utf-8").replace(old, new),
            encoding="utf-8",
        )
        repo = Repo(self.folder)
        repo.index.add(["doc.sdoc"])
        repo.index.commit("Save", author=who, committer=who)
        repo.close()

    def colleague_changes(self, old: str, new: str) -> None:
        """The colleague changes a sentence of the document and sends it."""
        path = self.root / f"colleague-{time.monotonic_ns()}"
        repo = Repo.clone_from(str(self.bare), str(path))
        document = path / "doc.sdoc"
        document.write_text(
            document.read_text(encoding="utf-8").replace(old, new),
            encoding="utf-8",
        )
        repo.index.add(["doc.sdoc"])
        repo.index.commit("Change", author=COLLEAGUE, committer=COLLEAGUE)
        repo.git.push("origin", "main")
        repo.close()

    def read(self, name: str = "doc.sdoc") -> str:
        return (self.folder / name).read_text(encoding="utf-8")

    def synchronize(
        self,
        role: Optional[str] = None,
        *,
        is_forced: bool = False,
        git_access: Optional[GitAccess] = None,
        user: str = "anna",
        has_guard: bool = True,
    ) -> bool:
        return (
            synchronize_project(
                str(self.folder),
                git_access=git_access
                if git_access is not None
                else GitAccess(),
                gate=self.gate,
                runtime=self.runtime,
                author_provider=lambda: AUTHOR,
                role=role,
                send_queue=self.queue,
                is_forced=is_forced,
                commit_guard=(
                    self._create_guard(role, user) if has_guard else None
                ),
            )
            is SyncOutcome.UPDATED
        )

    def _create_guard(self, role: Optional[str], user: str) -> CommitGuard:
        """The guard of the commits of the project, for the signed-in user."""
        config = ProjectConfig.default_config()
        folder = str(self.folder)
        return create_comment_guard(
            lambda: Principal(user=user, role=role),
            create_document_reader(config, folder),
            create_document_rewriter(config, folder),
        )

    def get_parents(self) -> int:
        repo = Repo(self.folder)
        try:
            return len(repo.head.commit.parents)
        finally:
            repo.close()


@pytest.fixture(name="project")
def fixture_project(tmp_path: Path) -> Project:
    return Project(tmp_path)


# The settings, the permissions, the interval.


def test_001_the_interval_is_five_minutes_and_is_read_without_failing(
    tmp_path: Path,
) -> None:
    path = tmp_path / "settings.json"
    assert load_settings(path).sync_interval_minutes == 5
    for stored, expected in (
        (10, 10),
        (1, 1),
        (120, 120),
        (0, 1),
        (-4, 1),
        (500, 120),
        ("ten", 5),
        (2.5, 5),
        (True, 5),
        (None, 5),
    ):
        path.write_text(json.dumps({"sync_interval_minutes": stored}))
        assert load_settings(path).sync_interval_minutes == expected, stored
    save_settings(DesktopSettings(sync_interval_minutes=7), path)
    assert load_settings(path).sync_interval_minutes == 7


def test_002_the_roles_that_update_resolve_abandon_and_publish() -> None:
    for role_ in (None, "reader", "reviewer", "author", "administrator"):
        assert can_update(role_) is True
    assert [
        can_resolve(role_)
        for role_ in (None, "reader", "reviewer", "author", "administrator")
    ] == [True, False, False, True, True]
    assert can_abandon("author") is True
    assert can_abandon("reader") is False
    assert [
        can_publish(role_) for role_ in (None, "author", "administrator")
    ] == [
        True,
        False,
        True,
    ]


def test_003_the_table_of_the_web_server_is_not_changed_by_the_desktop() -> (
    None
):
    overrides = get_route_role_overrides()

    assert overrides[("POST", "/actions/git/sync/resolve")] == "author"
    assert overrides[("POST", "/actions/git/sync")] == "reader"
    # The table of the web server keeps its rules for the synchronization.
    for key_ in overrides:
        assert ROUTE_ROLES[key_] == "administrator"


def _create_role_client(
    role: str, overrides: Optional[Dict[Any, str]]
) -> TestClient:
    def answer(_: Request) -> Response:
        return PlainTextResponse("done")

    application = Starlette(
        routes=[Route("/actions/git/sync/resolve", answer, methods=["POST"])]
    )
    kwargs: Dict[str, Any] = {"auth_mode": "desktop"}
    if overrides is not None:
        kwargs["role_overrides"] = overrides
    wrapped = RoleMiddleware(application, **kwargs)

    async def with_principal(scope: Any, receive: Any, send: Any) -> None:
        scope.setdefault("state", {})["principal"] = Principal(
            user="jdupont", role=role
        )
        await wrapped(scope, receive, send)

    return TestClient(with_principal)


def test_004_an_author_resolves_in_the_application_and_not_on_the_web() -> None:
    web = _create_role_client("author", None)
    application = _create_role_client("author", get_route_role_overrides())
    reader = _create_role_client("reader", get_route_role_overrides())

    assert web.post("/actions/git/sync/resolve").status_code == 403
    assert application.post("/actions/git/sync/resolve").status_code == 200
    assert reader.post("/actions/git/sync/resolve").status_code == 403


# The update.


def test_005_the_update_brings_the_changes_and_tells_the_server(
    project: Project,
) -> None:
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize() is True

    assert "steer left" in project.read()
    assert project.rebuilt == ["rebuilt"]
    assert [Path(path_).name for path_ in project.inhibited] == ["doc.sdoc"]
    # A fast-forward makes no commit: nothing to send.
    assert project.queue.notified == []
    assert project.get_parents() == 1


def test_006_nothing_to_bring_changes_nothing(project: Project) -> None:
    assert project.synchronize() is False
    assert project.rebuilt == []


def test_007_a_page_that_types_defers_the_update(project: Project) -> None:
    project.colleague_changes("shall steer", "shall steer left")
    project.runtime.leases.renew("page-1")

    with pytest.raises(UpdateDeferredError):
        project.synchronize()

    assert "steer left" not in project.read()
    project.runtime.leases.close()


def test_008_nothing_is_fetched_while_a_merge_waits(project: Project) -> None:
    project.change_statement("shall brake", "shall brake hard", COLLEAGUE)
    project.colleague_changes("shall brake", "shall brake softly")
    assert project.synchronize() is True
    assert (
        get_merge_key(
            DesktopGitService(str(project.folder), GitAccess()),
            str(project.folder),
        )
        != ""
    )
    # The server is gone: a synchronization that fetched would fail.
    Repo(project.folder).git.remote("set-url", "origin", "/nowhere/at/all")
    heads = project.rebuilt[:]

    assert project.synchronize() is False
    assert project.synchronize(is_forced=True) is False

    assert project.rebuilt == heads


def test_009_offline_the_update_fails_and_the_files_stay(
    project: Project,
) -> None:
    before = project.read()
    Repo(project.folder).git.remote("set-url", "origin", "/nowhere/at/all")

    with pytest.raises(WorkspaceError):
        project.synchronize()

    assert project.read() == before
    assert project.rebuilt == []


# The merge that is made alone.


def test_010_other_nodes_are_merged_without_a_question_and_sent(
    project: Project,
) -> None:
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize("author") is True

    text = project.read()
    assert "brake hard" in text and "steer left" in text
    assert project.get_parents() == 2
    repo = Repo(project.folder)
    assert repo.head.commit.author.email == "jeanne@example.org"
    repo.close()
    assert (
        get_merge_key(
            DesktopGitService(str(project.folder), GitAccess()),
            str(project.folder),
        )
        == ""
    )
    # The queue sends the merge, as it sends every commit.
    assert project.queue.notified == [str(project.folder)]
    assert project.rebuilt == ["rebuilt"]


@pytest.mark.parametrize("role", ["reader", "reviewer"])
def test_011_a_commenter_receives_the_update_by_a_merge_and_sends_it(
    project: Project, role: str
) -> None:
    # The comment of a reader or a reviewer is a commit that the queue sends:
    # until then, the update of that user is a merge, which keeps it.
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize(role) is True

    text = project.read()
    assert "brake hard" in text and "steer left" in text
    assert project.queue.notified == [str(project.folder)]


# The merge that waits.


def test_012_the_same_node_leaves_the_merge_waiting_with_the_local_text(
    project: Project,
) -> None:
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall brake", "shall brake softly")

    assert project.synchronize("author") is True

    service = DesktopGitService(str(project.folder), GitAccess())
    key = get_merge_key(service, str(project.folder))
    assert key != ""
    assert service.unmerged_paths(str(project.folder)) == ["doc.sdoc"]
    # The server of the project reads the local text until the user chooses.
    assert "brake hard" in project.read() and "<<<<" not in project.read()
    assert project.queue.notified == []
    assert project.rebuilt == ["rebuilt"]


@pytest.mark.parametrize("role", ["reader", "reviewer"])
def test_013_a_commenter_never_gets_a_window_and_takes_the_text_of_the_colleague(
    project: Project, role: str
) -> None:
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall brake", "shall brake softly")
    repo = Repo(project.folder)
    head = repo.head.commit.hexsha
    repo.close()

    assert project.synchronize(role) is True

    service = DesktopGitService(str(project.folder), GitAccess())
    assert get_merge_key(service, str(project.folder)) == ""
    assert "brake softly" in project.read()
    assert "brake hard" not in project.read()
    assert project.get_parents() == 2
    assert project.runtime.sync_notice_state == ""
    assert project.queue.notified == [str(project.folder)]
    repo = Repo(project.folder)
    assert repo.is_ancestor(head, "HEAD")
    repo.close()


def test_014_a_file_that_is_not_a_document_keeps_both_versions(
    project: Project,
) -> None:
    (project.folder / "picture.png").write_bytes(b"\x89PNG mine")
    repo = Repo(project.folder)
    repo.index.add(["picture.png"])
    repo.index.commit("Mine", author=AUTHOR_ACTOR, committer=AUTHOR_ACTOR)
    repo.close()
    project.colleague_sends({"picture.png": b"\x89PNG theirs"})
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize("author") is True

    # Nothing waits, nothing is lost: the two pictures and the new text.
    assert (project.folder / "picture.png").read_bytes() == b"\x89PNG mine"
    copy = project.folder / "picture (colleague).png"
    assert copy.read_bytes() == b"\x89PNG theirs"
    assert "steer left" in project.read()
    service = DesktopGitService(str(project.folder), GitAccess())
    assert get_merge_key(service, str(project.folder)) == ""
    assert project.runtime.sync_notice_state == "files_kept"
    text = project.runtime.sync_notice_text
    assert "picture.png" in text and "picture (colleague).png" in text
    assert "on this computer only" in text
    assert project.queue.notified == [str(project.folder)]


def test_015_a_file_that_a_colleague_changed_and_the_user_removed_stays(
    project: Project,
) -> None:
    (project.folder / "notes.txt").write_text("one\n")
    repo = Repo(project.folder)
    repo.index.add(["notes.txt"])
    repo.index.commit("Notes", author=AUTHOR_ACTOR, committer=AUTHOR_ACTOR)
    repo.git.push("origin", "main")
    repo.git.rm("notes.txt")
    repo.index.commit("Remove", author=AUTHOR_ACTOR, committer=AUTHOR_ACTOR)
    repo.close()
    project.colleague_sends({"notes.txt": "two\n"})

    assert project.synchronize("author") is True

    assert (project.folder / "notes.txt").read_text() == "two\n"
    assert "removed by you" in project.runtime.sync_notice_text


# The routes of the application.


def _create_application(project: Project, role: str = "author") -> Starlette:
    config = create_desktop_project_config(
        input_path=str(project.folder),
        port=None,
        principal_provider=lambda: Principal(user="jdupont", role=role),
    )
    return create_project_application(
        config,
        lambda: AUTHOR,
        GitAccess(),
        project.queue,  # type: ignore[arg-type]
    )


def _make_conflict(project: Project) -> None:
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall brake", "shall brake softly")
    assert project.synchronize("author") is True


def _get_conflict_regions(client: TestClient) -> str:
    return str(client.get("/actions/git/sync_conflicts").text)


def test_016_an_author_resolves_and_the_queue_sends_the_merge(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    application = _create_application(project)
    client = TestClient(application)
    runtime = get_project_runtime(str(project.folder))
    _make_conflict_with_runtime(project, runtime)
    page = _get_conflict_regions(client)
    assert 'data-wording="application"' in page
    assert "origin/" not in page
    choices = _read_choices(page)
    assert len(choices) == 1

    answer = client.post(
        "/actions/git/sync/resolve",
        data={
            "file": "doc.sdoc",
            "texts": json.dumps(
                {
                    region_: texts_["server"]
                    for region_, texts_ in choices.items()
                }
            ),
        },
    )

    assert answer.status_code == 200, answer.text
    assert answer.json()["ok"] is True
    assert "brake softly" in project.read()
    assert project.get_parents() == 2
    assert project.queue.notified == [str(project.folder)]
    service = DesktopGitService(str(project.folder), GitAccess())
    assert get_merge_key(service, str(project.folder)) == ""
    runtime.leases.close()


def _make_conflict_with_runtime(project: Project, runtime: Any) -> None:
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall brake", "shall brake softly")
    assert (
        synchronize_project(
            str(project.folder),
            git_access=GitAccess(),
            gate=get_project_gate(str(project.folder)),
            runtime=runtime,
            author_provider=lambda: AUTHOR,
            role="author",
            send_queue=project.queue,
        )
        is SyncOutcome.UPDATED
    )


def _read_choices(page: str) -> Dict[str, Dict[str, str]]:
    """The texts that each conflict of the window offers, by region."""
    match = re.search(
        r'<script type="application/json" id="gs-data">(.*?)</script>',
        page,
        re.DOTALL,
    )
    assert match is not None
    choices: Dict[str, Dict[str, str]] = json.loads(match.group(1))
    return choices


def test_017_a_reader_cannot_resolve_or_abandon(tmp_path: Path) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project, role="reader"))

    for path_ in ("/actions/git/sync/resolve", "/actions/git/sync/abort"):
        assert client.post(path_).status_code == 403


def test_018_abandoning_goes_back_and_holds_the_update_until_asked(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    application = _create_application(project)
    client = TestClient(application)
    runtime = get_project_runtime(str(project.folder))
    _make_conflict_with_runtime(project, runtime)

    answer = client.post("/actions/git/sync/abort")

    assert answer.status_code == 200
    service = DesktopGitService(str(project.folder), GitAccess())
    assert get_merge_key(service, str(project.folder)) == ""
    assert "brake hard" in project.read()
    # The same two sides: no new merge until the user asks for the update.
    assert (
        synchronize_project(
            str(project.folder),
            git_access=GitAccess(),
            gate=get_project_gate(str(project.folder)),
            runtime=runtime,
            author_provider=lambda: AUTHOR,
            role="author",
            send_queue=project.queue,
        )
        is SyncOutcome.UP_TO_DATE
    )
    update = client.post("/actions/git/sync")
    assert update.status_code == 200
    assert update.json()["state"] == "merge_waiting"
    runtime.leases.close()


def test_019_the_status_says_that_a_merge_waits_and_how_to_find_it(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project))
    runtime = get_project_runtime(str(project.folder))
    _make_conflict_with_runtime(project, runtime)

    answer = client.get(STATUS_PATH).json()

    assert answer["state"] == "merge_waiting"
    assert answer["detail"] != ""
    assert answer["detail"] == get_merge_key(
        DesktopGitService(str(project.folder), GitAccess()),
        str(project.folder),
    )
    for word_ in FORBIDDEN_WORDS:
        assert word_ not in answer["message"].lower().split(), word_
    runtime.leases.close()


def test_020_a_write_waits_for_the_merge_and_the_routes_of_the_merge_pass(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project))
    runtime = get_project_runtime(str(project.folder))
    _make_conflict_with_runtime(project, runtime)

    refused = client.post(
        "/actions/document/save_config",
        data={"document_mid": DOCUMENT_MID, "document[TITLE]": "Doc"},
    )

    assert refused.status_code == 409
    assert refused.headers[CONFLICT_HEADER] == "1"
    message = refused.json()["message"]
    assert "Choose which version to keep" in message
    lowered = message.lower()
    assert "423" not in lowered and "/git" not in lowered
    # The merge routes are not refused (here: 422, nothing chosen).
    assert (
        client.post(
            "/actions/git/sync/resolve", data={"file": "doc.sdoc"}
        ).status_code
        == 422
    )
    runtime.leases.close()


def _create_gate_client(
    runtime: ProjectRuntime, calls: List[str], is_merge_waiting: Any = None
) -> TestClient:
    def answer(request: Request) -> Response:
        calls.append(request.url.path)
        return PlainTextResponse("done")

    return TestClient(
        ProjectGateMiddleware(
            Starlette(
                routes=[
                    Route("/save", answer, methods=["POST"]),
                    Route(
                        "/actions/git/sync/resolve", answer, methods=["POST"]
                    ),
                    Route("/actions/git/sync/abort", answer, methods=["POST"]),
                    Route("/actions/git/tag", answer, methods=["POST"]),
                ]
            ),
            gate=ProjectGate(),
            get_committer=lambda: None,
            runtime=runtime,
            is_merge_waiting=is_merge_waiting,
        )
    )


def test_021_an_index_that_is_late_does_not_stop_the_merge_routes() -> None:
    runtime = ProjectRuntime()
    runtime.mark_files_changed()
    assert runtime.is_index_outdated is True
    calls: List[str] = []
    client = _create_gate_client(runtime, calls)

    saved = client.post("/save")
    resolved = client.post("/actions/git/sync/resolve")
    abandoned = client.post("/actions/git/sync/abort")

    assert saved.status_code == 409
    assert resolved.status_code == 200 and abandoned.status_code == 200
    assert calls == ["/actions/git/sync/resolve", "/actions/git/sync/abort"]


def test_022_a_merge_that_waits_refuses_the_writes_but_not_the_git_ones() -> (
    None
):
    runtime = ProjectRuntime()
    calls: List[str] = []
    client = _create_gate_client(runtime, calls, lambda: True)

    assert client.post("/save").status_code == 409
    assert client.post("/actions/git/tag").status_code == 200
    assert client.post("/actions/git/sync/resolve").status_code == 200
    assert calls == ["/actions/git/tag", "/actions/git/sync/resolve"]


def test_023_the_merge_message_is_in_the_language_of_the_user() -> None:
    i18n.set_language("fr")
    runtime = ProjectRuntime()
    client = _create_gate_client(runtime, [], lambda: True)

    message = client.post("/save").json()["message"]

    assert "Choisissez la version à garder" in message
    assert "merge" not in message.lower() and "git" not in message.lower()


def test_024_the_update_on_request_takes_no_gate_and_says_what_happened(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project, role="reader"))
    runtime = get_project_runtime(str(project.folder))
    project.colleague_changes("shall steer", "shall steer left")

    # A reader updates; the gate is taken by somebody else meanwhile: the
    # update of the network does not wait for it.
    answer = client.post("/actions/git/sync")

    assert answer.status_code == 200
    assert answer.json()["state"] == "updated"
    assert "steer left" in project.read()
    again = client.post("/actions/git/sync")
    assert again.json()["state"] == "up_to_date"
    runtime.leases.close()


def test_025_the_update_on_request_defers_while_the_user_types(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project))
    runtime = get_project_runtime(str(project.folder))
    project.colleague_changes("shall steer", "shall steer left")
    runtime.leases.renew("page-1")

    answer = client.post("/actions/git/sync")

    assert answer.json()["state"] == "deferred"
    assert "steer left" not in project.read()
    runtime.leases.close()


def test_026_a_failed_update_has_a_message_without_the_words_of_the_tool(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project))
    runtime = get_project_runtime(str(project.folder))
    Repo(project.folder).git.remote("set-url", "origin", "/nowhere/at/all")

    answer = client.post("/actions/git/sync")

    assert answer.status_code == 502
    message = answer.json()["message"].lower()
    for word_ in FORBIDDEN_WORDS:
        assert word_ not in message.split(), word_
    assert "nowhere" not in message
    runtime.leases.close()


# The status, the texts.


def test_027_the_order_of_what_the_user_is_told() -> None:
    waiting = ProjectStatus(SendState.WAITING_NETWORK, 2)
    kept = ProjectStatus(SendState.FILES_KEPT, message="x")
    blocked = ProjectStatus(SendState.UPDATE_BLOCKED, message="y")

    assert get_project_status("", waiting, merge_key="abc").state is (
        SendState.MERGE_WAITING
    )
    assert get_project_status("x", waiting, merge_key="abc").state is (
        SendState.NOT_SAVED
    )
    assert get_project_status("", waiting, notice=kept) == waiting
    assert get_project_status("", None, notice=kept) == kept
    assert get_project_status("", waiting, notice=blocked) == blocked


# The timers.


def _create_manager(
    tmp_path: Path, updates: List[str], interval: Optional[float] = 0.05
) -> ProjectServerManager:
    class FakeServer:
        start_url = "http://127.0.0.1:1/start"
        direct_url = "http://127.0.0.1:1/"
        is_bootstrapped = True

        def set_bootstrap_listener(self, listener: Any) -> None:
            pass

        def start(self) -> None:
            pass

        def wait_until_ready(self) -> None:
            pass

        def stop(self) -> None:
            pass

    return ProjectServerManager(
        server_factory=lambda *_: FakeServer(),
        updater=lambda folder_: updates.append(folder_) is None and False,
        settings_path=tmp_path / "settings.json",
        eviction_delay_seconds=0,
        sync_interval_seconds=interval,
    )


def test_028_an_open_project_is_synchronized_again_after_the_interval(
    tmp_path: Path,
) -> None:
    updates: List[str] = []
    manager = _create_manager(tmp_path, updates)

    manager.open("a", "/projects/a")

    assert _wait_for(lambda: len(updates) >= 3)
    manager.stop_all()


def test_029_the_timer_ends_with_the_project_the_pause_and_the_closing(
    tmp_path: Path,
) -> None:
    updates: List[str] = []
    manager = _create_manager(tmp_path, updates)
    manager.open("a", "/projects/a")
    manager.open("b", "/projects/b")
    assert _wait_for(lambda: len(updates) >= 4)

    manager.stop_project("a")
    time.sleep(0.2)
    count_a = updates.count("/projects/a")
    time.sleep(0.3)
    assert updates.count("/projects/a") == count_a
    assert _wait_for(lambda: updates.count("/projects/b") > 0)

    manager.pause_timers()
    time.sleep(0.2)
    paused = len(updates)
    time.sleep(0.3)
    assert len(updates) == paused
    assert manager._sync_timers == {}  # noqa: SLF001

    manager.resume_timers()
    assert _wait_for(lambda: len(updates) > paused)

    manager.stop_all()
    time.sleep(0.2)
    stopped = len(updates)
    time.sleep(0.3)
    assert len(updates) == stopped
    assert manager._sync_timers == {}  # noqa: SLF001


def test_030_the_interval_is_the_setting_of_the_user_in_minutes(
    tmp_path: Path,
) -> None:
    save_settings(
        DesktopSettings(sync_interval_minutes=12), tmp_path / "settings.json"
    )
    manager = _create_manager(tmp_path, [], interval=None)

    assert manager._get_interval_seconds() == 720.0  # noqa: SLF001
    default = _create_manager(tmp_path / "other", [], interval=None)
    assert default._get_interval_seconds() == 300.0  # noqa: SLF001


def test_031_a_merge_that_waits_stops_the_next_synchronizations(
    project: Project,
) -> None:
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall brake", "shall brake softly")
    assert project.synchronize("author") is True
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize("author") is False
    assert "steer left" not in project.read()


# The words of the windows.

BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|branch|"
    r"merge|merged|rebase|fatal|remote|origin|repository|fetch)\b",
    re.IGNORECASE,
)


def _get_visible_text(page: str) -> str:
    """What the user reads of a Turbo stream: no script, no tag."""
    without_scripts = re.sub(r"<script.*?</script>", " ", page, flags=re.DOTALL)
    return re.sub(r"<[^>]+>", " ", without_scripts)


def _get_environment_globals(application: Starlette) -> Dict[str, Any]:
    context = application.state.project_context
    environment = context.html_templates.jinja_environment().environment
    return environment.globals  # type: ignore[no-any-return]


def _render_waiting_dialog(application: Starlette) -> str:
    """The shared window of a merge that waits, as the web server shows it."""
    context = application.state.project_context
    return str(
        context.env().render_template_as_markup(
            "features/git_sync/stream_sync.jinja.html",
            message="",
            result=None,
            waiting=True,
            conflicts=["doc.sdoc"],
            has_remote=True,
            can_sync=True,
        )
    )


def test_032_the_windows_of_the_merge_have_no_word_of_git_in_the_application(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = Project(tmp_path)
    application = _create_application(project)
    client = TestClient(application)
    runtime = get_project_runtime(str(project.folder))
    _make_conflict_with_runtime(project, runtime)

    conflicts = _get_conflict_regions(client)
    waiting = _render_waiting_dialog(application)
    finished = client.get("/actions/git/sync_dialog?merged=1&pushed=0").text

    for page_ in (conflicts, waiting, finished):
        words = BANNED_WORDS.findall(_get_visible_text(page_))
        assert words == [], words
    visible = _get_visible_text(conflicts)
    assert "Keep my version" in visible and "Later" in visible
    assert "Keep my colleague's version" in visible
    assert 'data-requires-role="author"' in conflicts
    assert 'data-requires-role="author"' in waiting
    assert "are combined" in finished

    # The web server keeps its words and its role, to the character.
    for name_ in (
        "desktop_application",
        "desktop_resolve_role",
        "desktop_indicator",
    ):
        monkeypatch.delitem(_get_environment_globals(application), name_)
    web = client.get("/actions/git/sync_conflicts").text
    web_dialog = _render_waiting_dialog(application)
    for phrase_ in (
        "origin/main",
        "Keep the server",
        "Keep the local",
        "Abandon the merge",
        "Finish this document",
        "Conflict: both sides changed this",
        "(the text of the document, as written in the .sdoc file)",
    ):
        assert phrase_ in web, phrase_
    assert "Abandon the merge" in web_dialog
    assert "A merge is waiting for its conflicts to be solved" in web_dialog
    assert 'data-requires-role="administrator"' in web
    assert 'data-requires-role="administrator"' in web_dialog
    assert "data-wording" not in web
    runtime.leases.close()


def test_033_the_windows_are_in_french_without_the_english_words_of_git(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project))
    runtime = get_project_runtime(str(project.folder))
    _make_conflict_with_runtime(project, runtime)
    i18n.set_language("fr")

    conflicts = _get_conflict_regions(client)

    visible = _get_visible_text(conflicts)
    assert "Garder ma version" in visible
    assert "Plus tard" in visible
    assert BANNED_WORDS.findall(visible) == []
    runtime.leases.close()


# The watcher of the files is told before the files change, never after.


class WatchedProject:
    """A project with its server, and its watcher of the files that runs."""

    def __init__(self, project: Project, role: str = "author") -> None:
        self.project: Project = project
        self.application: Starlette = _create_application(project, role)
        self.runtime: ProjectRuntime = get_project_runtime(str(project.folder))
        self.client: TestClient = TestClient(self.application)
        self.watcher: Any = (
            self.application.state.project_context.document_watcher
        )
        self.watcher._debounce_seconds = 0.05
        self._last_touch: float = time.monotonic()
        touched = self.watcher._on_document_touched

        def on_touched(path: str) -> None:
            self._last_touch = time.monotonic()
            touched(path)

        self.watcher._on_document_touched = on_touched
        self.watcher.start()

    def synchronize(self, role: str = "author") -> SyncOutcome:
        return synchronize_project(
            str(self.project.folder),
            git_access=GitAccess(),
            gate=get_project_gate(str(self.project.folder)),
            runtime=self.runtime,
            author_provider=lambda: AUTHOR,
            role=role,
            send_queue=self.project.queue,
        )

    def wait_until_quiet(self) -> None:
        """
        The events of the update are over. The server builds its index while
        the watcher waits for the processor, so they can come late.
        """
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            is_quiet = time.monotonic() - self._last_touch > 0.5
            if is_quiet and len(self.watcher._pending_paths) == 0:
                return
            time.sleep(0.02)

    def assert_outside_change_is_seen(self, name: str = "doc.sdoc") -> None:
        """What an editor of the user writes next is read by the server."""
        self.wait_until_quiet()
        revision = self.runtime.revision
        document = self.project.folder / name
        text = f"[DOCUMENT]\nTITLE: Outside {time.monotonic_ns()}\n"
        if name == "doc.sdoc":
            text = document.read_text(encoding="utf-8").replace(
                "shall steer", "shall steer outside"
            )
        document.write_text(text, encoding="utf-8")
        assert _wait_for(lambda: self.runtime.revision > revision, 10.0)
        assert self.watcher._inhibited_paths == set()


@pytest.fixture(name="watched")
def fixture_watched(tmp_path: Path) -> Iterator[WatchedProject]:
    watched = WatchedProject(Project(tmp_path))
    yield watched
    watched.watcher.stop()
    watched.runtime.leases.close()


def _slow_down(
    monkeypatch: pytest.MonkeyPatch, name: str, seconds: float = 0.5
) -> None:
    """Git is slow: the files are written, and the call ends much later."""
    original = getattr(DesktopGitService, name)

    def slow(*arguments: Any, **keywords: Any) -> Any:
        result = original(*arguments, **keywords)
        time.sleep(seconds)
        return result

    monkeypatch.setattr(DesktopGitService, name, slow)


def test_034_a_slow_fast_forward_does_not_hide_the_next_outside_change(
    watched: WatchedProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    watched.project.colleague_changes("shall brake", "shall brake softly")
    _slow_down(monkeypatch, "fast_forward")

    assert watched.synchronize() is SyncOutcome.UPDATED

    assert "brake softly" in watched.project.read()
    watched.assert_outside_change_is_seen()


def test_035_a_slow_pull_does_not_hide_the_next_outside_change(
    watched: WatchedProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    watched.project.colleague_changes("shall brake", "shall brake softly")
    original = workspace._list_changed_paths

    def slow(*arguments: Any) -> List[str]:
        paths = original(*arguments)
        time.sleep(0.5)
        return paths

    monkeypatch.setattr(workspace, "_list_changed_paths", slow)

    assert pull_project(
        str(watched.project.folder),
        gate=get_project_gate(str(watched.project.folder)),
        runtime=watched.runtime,
    )

    assert "brake softly" in watched.project.read()
    watched.assert_outside_change_is_seen()


def test_036_a_slow_merge_does_not_hide_the_next_outside_change(
    watched: WatchedProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    watched.project.change_statement(
        "shall brake", "shall brake hard", AUTHOR_ACTOR
    )
    watched.project.colleague_changes("shall steer", "shall steer left")
    _slow_down(monkeypatch, "start_merge")

    assert watched.synchronize() is SyncOutcome.UPDATED

    assert "brake hard" in watched.project.read()
    assert "steer left" in watched.project.read()
    watched.assert_outside_change_is_seen()


def test_037_a_slow_abandon_does_not_hide_the_next_outside_change(
    watched: WatchedProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    watched.project.change_statement(
        "shall brake", "shall brake hard", AUTHOR_ACTOR
    )
    watched.project.colleague_changes("shall brake", "shall brake softly")
    watched.project.colleague_sends({"other.sdoc": "[DOCUMENT]\nTITLE: O\n"})
    assert watched.synchronize() is SyncOutcome.UPDATED
    assert (watched.project.folder / "other.sdoc").exists()
    _slow_down(monkeypatch, "abort_merge")

    answer = watched.client.post("/actions/git/sync/abort")

    assert answer.status_code == 200
    # The file that the merge brought is gone with the merge.
    assert not (watched.project.folder / "other.sdoc").exists()
    watched.assert_outside_change_is_seen("other.sdoc")


def test_038_a_merge_that_does_not_change_a_file_leaves_no_inhibition(
    watched: WatchedProject,
) -> None:
    # The document that only the user changed is in the listing that Git
    # gives before the merge, and the merge does not write it: nobody keeps
    # its inhibition.
    watched.project.change_statement(
        "shall brake", "shall brake hard", AUTHOR_ACTOR
    )
    watched.project.colleague_sends({"other.sdoc": "[DOCUMENT]\nTITLE: O\n"})

    assert watched.synchronize() is SyncOutcome.UPDATED

    watched.wait_until_quiet()
    assert watched.watcher._inhibited_paths == set()
    watched.assert_outside_change_is_seen()


def test_039_the_inhibition_of_a_save_that_waits_is_not_taken_back(
    watched: WatchedProject,
) -> None:
    # A save of the user, whose event the watcher has not looked at yet, is
    # inhibited by the server. The merge does not write that file: the
    # inhibition is the one of the save, and it stays.
    document = str(watched.project.folder / "doc.sdoc")
    watched.project.change_statement(
        "shall brake", "shall brake hard", AUTHOR_ACTOR
    )
    watched.project.colleague_sends({"other.sdoc": "[DOCUMENT]\nTITLE: O\n"})
    watched.wait_until_quiet()
    watched.watcher.inhibit_next_change(document)

    assert watched.synchronize() is SyncOutcome.UPDATED

    assert document in watched.watcher._inhibited_paths


def test_040_a_commenter_whose_merge_does_not_read_back_is_told_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project, role="reader"))
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall brake", "shall brake softly")
    before = project.read()

    def get_unreadable_texts(
        regions: List[Region],
        markdown: bool = False,
        other_identities: Optional[Set[str]] = None,
    ) -> Dict[int, str]:
        del markdown, other_identities
        return dict.fromkeys(conflict_indexes(regions), "[REQUIREMENT\n")

    monkeypatch.setattr(
        project_sync, "get_texts_for_commenter", get_unreadable_texts
    )

    answer = client.post("/actions/git/sync")

    assert answer.status_code == 200
    assert answer.json()["state"] == "update_blocked"
    assert answer.json()["message"] == get_update_blocked_text()
    assert "up to date" not in answer.text
    service = DesktopGitService(str(project.folder), GitAccess())
    assert get_merge_key(service, str(project.folder)) == ""
    assert not service.is_operation_in_progress(str(project.folder))
    assert project.read() == before
    get_project_runtime(str(project.folder)).leases.close()


# The copy of the colleague stays on this computer.


def _commit_picture_of_user(project: Project, name: str) -> None:
    target = project.folder / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"\x89PNG mine")
    repo = Repo(project.folder)
    repo.index.add([name])
    repo.index.commit("Mine", author=AUTHOR_ACTOR, committer=AUTHOR_ACTOR)
    repo.close()


def _get_exclude_lines(project: Project) -> List[str]:
    path = project.folder / ".git" / "info" / "exclude"
    return [
        line_
        for line_ in path.read_text(encoding="utf-8").split("\n")
        if line_ != ""
        and not line_.startswith("#")
        and line_ != BYTECODE_EXCLUDE_PATTERN
    ]


def _is_excluded(project: Project, relative: str) -> bool:
    repo = Repo(project.folder)
    try:
        # check-ignore answers 0 for an ignored path and 1 for the others.
        repo.git.check_ignore("-q", "--", relative)
    except GitCommandError:
        return False
    finally:
        repo.close()
    return True


def test_041_the_copy_of_the_colleague_is_in_no_commit_and_not_in_status(
    project: Project,
) -> None:
    _commit_picture_of_user(project, "picture.png")
    project.colleague_sends({"picture.png": b"\x89PNG theirs"})

    assert project.synchronize("author") is True

    copy = project.folder / "picture (colleague).png"
    assert copy.read_bytes() == b"\x89PNG theirs"
    repo = Repo(project.folder)
    try:
        committed = str(repo.git.ls_tree("-r", "--name-only", "HEAD"))
        status = str(repo.git.status("--porcelain=v1", "--untracked-files=all"))
        indexed = str(repo.git.ls_files())
    finally:
        repo.close()
    assert "picture.png" in committed.split("\n")
    assert "picture (colleague).png" not in committed
    assert "picture (colleague).png" not in indexed
    assert status == ""
    assert _get_exclude_lines(project) == ["/picture (colleague).png"]
    # Nothing of the copy is among the files that wait to be sent.
    service = DesktopGitService(str(project.folder), GitAccess())
    assert str(copy) not in service.list_changed_paths(str(project.folder))


def test_042_two_copies_of_the_same_file_write_one_line_each(
    project: Project,
) -> None:
    _commit_picture_of_user(project, "picture.png")
    project.colleague_sends({"picture.png": b"\x89PNG theirs"})
    assert project.synchronize("author") is True
    project.colleague_sends({"picture.png": b"\x89PNG theirs again"})
    assert project.synchronize("author") is True

    assert (project.folder / "picture (colleague).png").read_bytes() == (
        b"\x89PNG theirs"
    )
    assert (project.folder / "picture (colleague 2).png").read_bytes() == (
        b"\x89PNG theirs again"
    )
    assert _get_exclude_lines(project) == [
        "/picture (colleague).png",
        "/picture (colleague 2).png",
    ]
    repo = Repo(project.folder)
    try:
        status = str(repo.git.status("--porcelain=v1", "--untracked-files=all"))
    finally:
        repo.close()
    assert status == ""


def test_043_a_line_that_exists_is_not_written_again(project: Project) -> None:
    service = DesktopGitService(str(project.folder), GitAccess())
    repo = Repo(project.folder)
    try:
        # A file that has no end of line, as an editor can leave it.
        exclude = project.folder / ".git" / "info" / "exclude"
        exclude.write_text("/other", encoding="utf-8")
        service._exclude_path(repo, str(project.folder), "a (colleague).png")
        service._exclude_path(repo, str(project.folder), "a (colleague).png")
    finally:
        repo.close()

    assert _get_exclude_lines(project) == ["/other", "/a (colleague).png"]


@pytest.mark.parametrize(
    ("name", "other"),
    [
        ("pic[1].png", "pic1 (colleague).png"),
        ("pic*.png", "picture (colleague).png"),
        ("pic?.png", "picx (colleague).png"),
        ("#pic.png", "pic (colleague).png"),
        ("!pic.png", "pic (colleague).png"),
        ("pic.png ", "pic (colleague).png"),
        ("pic one.png", "pic (colleague).png"),
        ("sub folder/pic.png", "pic (colleague).png"),
    ],
)
def test_044_a_name_with_special_characters_is_excluded_as_it_is(
    project: Project, name: str, other: str
) -> None:
    _commit_picture_of_user(project, name)
    project.colleague_sends({name: b"\x89PNG theirs"})

    assert project.synchronize("author") is True

    directory, file_name = os.path.split(name)
    stem, extension = os.path.splitext(file_name)
    copy = os.path.join(directory, f"{stem} (colleague){extension}")
    assert (project.folder / copy).read_bytes() == b"\x89PNG theirs"
    assert _is_excluded(project, copy) is True
    # The pattern matches this file and no other: not the file of the user,
    # and not a name that the special characters would match.
    assert _is_excluded(project, name) is False
    assert _is_excluded(project, other) is False
    repo = Repo(project.folder)
    try:
        status = str(repo.git.status("--porcelain=v1", "--untracked-files=all"))
    finally:
        repo.close()
    assert status == ""


def test_045_a_backslash_in_the_name_is_escaped(project: Project) -> None:
    service = DesktopGitService(str(project.folder), GitAccess())
    repo = Repo(project.folder)
    try:
        service._exclude_path(repo, str(project.folder), "a\\b (colleague).png")
    finally:
        repo.close()

    assert _get_exclude_lines(project) == ["/a\\\\b (colleague).png"]
    assert _is_excluded(project, "a\\b (colleague).png") is True
    assert _is_excluded(project, "ab (colleague).png") is False


# The lines of the application in ".git/info/exclude" follow their copies.


def _get_status(project: Project) -> str:
    repo = Repo(project.folder)
    try:
        return str(repo.git.status("--porcelain=v1", "--untracked-files=all"))
    finally:
        repo.close()


def _keep_a_copy(project: Project) -> Path:
    _commit_picture_of_user(project, "picture.png")
    project.colleague_sends({"picture.png": b"\x89PNG theirs"})
    assert project.synchronize("author") is True
    copy = project.folder / "picture (colleague).png"
    assert copy.exists()
    return copy


def test_046_the_lines_of_the_application_are_in_a_block_of_their_own(
    project: Project,
) -> None:
    exclude = project.folder / ".git" / "info" / "exclude"
    exclude.write_text(exclude.read_text() + "/mine.log\n", encoding="utf-8")

    _keep_a_copy(project)

    lines = exclude.read_text(encoding="utf-8").split("\n")
    begin = lines.index(EXCLUDE_BLOCK_BEGIN)
    end = lines.index(EXCLUDE_BLOCK_END)
    assert lines[begin + 1 : end] == ["/picture (colleague).png"]
    # What the user wrote stays where it is, outside of the block.
    assert "/mine.log" in lines[:begin]
    assert "/mine.log" not in lines[begin:end]


def test_047_a_copy_that_is_removed_is_forgotten_at_the_next_update(
    project: Project,
) -> None:
    copy = _keep_a_copy(project)
    # While the copy is there, its line stays through an update.
    assert project.synchronize("author") is False
    assert _get_exclude_lines(project) == ["/picture (colleague).png"]

    copy.unlink()
    project.synchronize("author")

    assert _get_exclude_lines(project) == []
    # A file saved at this path afterwards is an ordinary file: it is shared.
    copy.write_bytes(b"a new file")
    assert _get_status(project) == '?? "picture (colleague).png"'
    service = DesktopGitService(str(project.folder), GitAccess())
    assert str(copy) in service.list_changed_paths(str(project.folder))
    # The lines that are not the application's are not touched.
    exclude = project.folder / ".git" / "info" / "exclude"
    assert EXCLUDE_BLOCK_BEGIN not in exclude.read_text(encoding="utf-8")


def test_048_a_copy_that_is_renamed_is_shared(project: Project) -> None:
    copy = _keep_a_copy(project)
    assert _get_status(project) == ""

    copy.rename(project.folder / "picture of the colleague.png")

    # The new name was never hidden, and the old line goes at the next update.
    assert _get_status(project) == '?? "picture of the colleague.png"'
    project.synchronize("author")
    assert _get_exclude_lines(project) == []


def test_049_only_the_lines_of_missing_files_are_forgotten(
    project: Project,
) -> None:
    first = _keep_a_copy(project)
    project.colleague_sends({"picture.png": b"\x89PNG theirs again"})
    assert project.synchronize("author") is True
    second = project.folder / "picture (colleague 2).png"
    assert second.exists()
    exclude = project.folder / ".git" / "info" / "exclude"
    # A line that is not a path of this application stays.
    text = exclude.read_text(encoding="utf-8").replace(
        EXCLUDE_BLOCK_END, "/odd?name.png\n" + EXCLUDE_BLOCK_END
    )
    exclude.write_text(text, encoding="utf-8")

    first.unlink()
    project.synchronize("author")

    assert _get_exclude_lines(project) == [
        "/picture (colleague 2).png",
        "/odd?name.png",
    ]
    second.unlink()
    project.synchronize("author")
    assert _get_exclude_lines(project) == ["/odd?name.png"]


def test_050_the_notice_says_how_to_share_the_copy(project: Project) -> None:
    _keep_a_copy(project)

    text = project.runtime.sync_notice_text

    assert "on this computer only" in text
    assert "rename the file" in text


# The bytecode of Python never stops an update.

BYTECODE = "__pycache__/strictdoc_config.cpython-310.pyc"


def _use_file_address(project: Project) -> None:
    """The project reaches its bare repository by a "file://" address."""
    repo = Repo(project.folder)
    try:
        repo.git.remote("set-url", "origin", project.bare.as_uri())
    finally:
        repo.close()


def _write_bytecode_here(project: Project, content: bytes) -> None:
    """Write the file as Python does when it loads the configuration."""
    target = project.folder / BYTECODE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)


def _share_bytecode(project: Project) -> None:
    """The bytecode is tracked, as in a project served by an older version."""
    project.colleague_sends({BYTECODE: b"bytecode 1"})
    assert project.synchronize("author") is True


def _get_bytecode_authors(project: Project) -> Set[str]:
    repo = Repo(project.folder)
    try:
        listing = str(repo.git.log("--format=%ae", "--", "__pycache__"))
    finally:
        repo.close()
    return set(listing.split())


def _get_bytecode_difference(project: Project) -> str:
    repo = Repo(project.folder)
    try:
        return str(repo.git.diff("HEAD^2", "HEAD", "--", "__pycache__"))
    finally:
        repo.close()


def test_051_an_untracked_bytecode_does_not_stop_the_fast_forward(
    project: Project,
) -> None:
    """
    An untracked bytecode file at the path that a colleague sent.
    """
    _use_file_address(project)
    _write_bytecode_here(project, b"bytecode here")
    project.colleague_sends({BYTECODE: b"bytecode of the colleague"})
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize("author") is True

    assert "steer left" in project.read()
    assert project.get_parents() == 1
    assert (project.folder / BYTECODE).read_bytes() == (
        b"bytecode of the colleague"
    )
    assert _get_status(project) == ""
    assert _get_bytecode_authors(project) == {"colleague@example.org"}


def test_052_an_untracked_bytecode_does_not_stop_the_merge(
    project: Project,
) -> None:
    """
    An untracked bytecode file at the path that a colleague sent, with a
    commit of the user: the update is a merge.
    """
    _use_file_address(project)
    _write_bytecode_here(project, b"bytecode here")
    project.colleague_sends({BYTECODE: b"bytecode of the colleague"})
    project.colleague_changes("shall steer", "shall steer left")
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)

    assert project.synchronize("author") is True

    text = project.read()
    assert "brake hard" in text
    assert "steer left" in text
    assert project.get_parents() == 2
    assert (project.folder / BYTECODE).read_bytes() == (
        b"bytecode of the colleague"
    )
    assert _get_status(project) == ""
    assert _get_bytecode_difference(project) == ""
    assert _get_bytecode_authors(project) == {"colleague@example.org"}
    assert project.queue.notified == [str(project.folder)]


def test_053_a_shared_bytecode_written_here_does_not_stop_the_fast_forward(
    project: Project,
) -> None:
    """
    A tracked bytecode file that Python rewrote, and a colleague who sends
    another one.
    """
    _use_file_address(project)
    _share_bytecode(project)
    _write_bytecode_here(project, b"bytecode here")
    project.colleague_sends({BYTECODE: b"bytecode 2"})
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize("author") is True

    assert "steer left" in project.read()
    assert project.get_parents() == 1
    assert (project.folder / BYTECODE).read_bytes() == b"bytecode 2"
    assert _get_status(project) == ""
    # A tracked file that Python rewrote is not a change of the user.
    _write_bytecode_here(project, b"bytecode here again")
    service = DesktopGitService(str(project.folder), GitAccess())
    assert service.list_changed_paths(str(project.folder)) == []


def test_054_a_shared_bytecode_written_here_does_not_stop_the_merge(
    project: Project,
) -> None:
    """
    A tracked bytecode file that Python rewrote, a colleague who sends
    another one, and a commit of the user: the update is a merge.
    """
    _use_file_address(project)
    _share_bytecode(project)
    _write_bytecode_here(project, b"bytecode here")
    project.colleague_sends({BYTECODE: b"bytecode 2"})
    project.colleague_changes("shall steer", "shall steer left")
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)

    assert project.synchronize("author") is True

    text = project.read()
    assert "brake hard" in text
    assert "steer left" in text
    assert project.get_parents() == 2
    assert (project.folder / BYTECODE).read_bytes() == b"bytecode 2"
    assert _get_bytecode_difference(project) == ""
    assert _get_bytecode_authors(project) == {"colleague@example.org"}


def test_055_the_bytecode_line_is_in_a_block_of_its_own_written_once(
    project: Project,
) -> None:
    """
    The line that hides "__pycache__" is in a block of the application, apart
    from the block of the copies, and the lines of the user stay.
    """
    _use_file_address(project)
    exclude = project.folder / ".git" / "info" / "exclude"
    exclude.write_text(exclude.read_text() + "/mine.log\n", encoding="utf-8")
    _write_bytecode_here(project, b"bytecode here")

    project.colleague_changes("shall steer", "shall steer left")
    assert project.synchronize("author") is True
    project.colleague_changes("steer left", "steer far left")
    assert project.synchronize("author") is True

    lines = exclude.read_text(encoding="utf-8").split("\n")
    assert lines.count(BYTECODE_BLOCK_BEGIN) == 1
    begin = lines.index(BYTECODE_BLOCK_BEGIN)
    end = lines.index(BYTECODE_BLOCK_END)
    assert lines[begin + 1 : end] == [BYTECODE_EXCLUDE_PATTERN]
    assert "/mine.log" in lines
    assert EXCLUDE_BLOCK_BEGIN not in lines
    assert _is_excluded(project, BYTECODE) is True
    assert _get_status(project) == ""


def test_056_the_sending_fast_forwards_over_a_shared_bytecode_written_here(
    project: Project,
) -> None:
    """
    The sending fast-forwards first: a tracked bytecode file that Python
    rewrote does not stop it.
    """
    _use_file_address(project)
    _share_bytecode(project)
    _write_bytecode_here(project, b"bytecode here")
    project.colleague_sends({BYTECODE: b"bytecode 2"})

    service = DesktopGitService(str(project.folder), GitAccess())
    service.push(str(project.folder))

    assert (project.folder / BYTECODE).read_bytes() == b"bytecode 2"
    repo = Repo(project.folder)
    try:
        head = str(repo.git.rev_parse("HEAD"))
        remote_head = str(repo.git.rev_parse("origin/main"))
    finally:
        repo.close()
    assert head == remote_head
    assert _get_status(project) == ""


@pytest.mark.parametrize("role", ["reader", "reviewer", "author"])
def test_057_a_comment_and_a_change_of_the_same_node_merge_for_every_role(
    project: Project, role: str
) -> None:
    comment = format_comment(
        Comment(
            body="Not testable.",
            id="c0ffee01",
            author="anna",
            date="2026-01-01T00:00:00Z",
        )
    )
    project.change_statement(
        "STATEMENT: The system shall brake.\n",
        f"STATEMENT: The system shall brake.\nCOMMENT: >>>\n{comment}\n<<<\n",
        AUTHOR_ACTOR,
    )
    project.colleague_changes(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake hard.\nRATIONALE: Wet roads.\n",
    )

    assert project.synchronize(role) is True

    text = project.read()
    assert "brake hard" in text and "Wet roads" in text
    assert text.count("id=c0ffee01") == 1 and "Not testable." in text
    service = DesktopGitService(str(project.folder), GitAccess())
    assert get_merge_key(service, str(project.folder)) == ""
    assert project.get_parents() == 2
    assert project.queue.notified == [str(project.folder)]


def _get_comment_block(identifier: str, author: str = "rita") -> str:
    comment = format_comment(
        Comment(
            body="A remark.",
            id=identifier,
            author=author,
            date="2026-01-01T00:00:00Z",
        )
    )
    return f"COMMENT: >>>\n{comment}\n<<<\n"


def _assert_update_is_blocked(project: Project, before: str, head: str) -> None:
    """The files, the head and the merge are as they were; the user knows."""
    service = DesktopGitService(str(project.folder), GitAccess())
    assert get_merge_key(service, str(project.folder)) == ""
    assert not service.is_operation_in_progress(str(project.folder))
    assert project.read() == before
    repo = Repo(project.folder)
    assert repo.head.commit.hexsha == head
    repo.close()
    assert project.runtime.sync_notice_state == "update_blocked"
    assert project.runtime.sync_notice_text == get_update_blocked_text()
    assert project.queue.notified == []


@pytest.mark.parametrize("role", ["reader", "reviewer"])
def test_058_a_commenter_whose_comment_has_no_place_in_the_text_is_blocked(
    project: Project, role: str
) -> None:
    # A node without MID and UID that the colleague changed is a removed node
    # and a new one: the comment of the user has nowhere to go, and it must
    # not vanish from the file without a word.
    project.colleague_sends(
        {"doc.sdoc": DOCUMENT + "\n[TEXT]\nSTATEMENT: Intro.\n"}
    )
    assert project.synchronize("author") is True
    project.queue.notified.clear()
    project.change_statement(
        "STATEMENT: Intro.\n",
        "STATEMENT: Intro.\n" + _get_comment_block("c0ffee01"),
        AUTHOR_ACTOR,
    )
    project.colleague_changes(
        "STATEMENT: Intro.\n", "STATEMENT: Intro, changed.\n"
    )
    before = project.read()
    repo = Repo(project.folder)
    head = repo.head.commit.hexsha
    repo.close()

    assert project.synchronize(role) is False

    assert "id=c0ffee01" in before
    _assert_update_is_blocked(project, before, head)


def test_059_a_merge_that_goes_beyond_comments_is_refused_for_a_commenter(
    project: Project,
) -> None:
    # The user committed a change of the text by hand, on a node that the
    # colleague did not touch: the merge would send it, so the guard of the
    # comments looks at the merge against the server before it is committed.
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.change_statement("shall steer", "shall steer right", AUTHOR_ACTOR)
    project.colleague_changes("shall brake", "shall brake softly")
    before = project.read()
    repo = Repo(project.folder)
    head = repo.head.commit.hexsha
    repo.close()

    assert project.synchronize("reviewer") is False

    _assert_update_is_blocked(project, before, head)


def test_060_a_comment_written_in_the_name_of_a_colleague_blocks_the_merge(
    project: Project,
) -> None:
    # A commit made by hand adds a comment under the name of a colleague,
    # next to a change of the colleague's text. The merge that the application
    # resolves holds that comment: the guard of the project, which knows the
    # user who is signed in, refuses it, whoever wrote the comment.
    project.change_statement(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake.\n"
        + _get_comment_block("c0ffee09", author="colleague"),
        AUTHOR_ACTOR,
    )
    project.colleague_changes(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake hard.\nRATIONALE: Wet roads.\n",
    )
    before = project.read()
    repo = Repo(project.folder)
    head = repo.head.commit.hexsha
    repo.close()

    assert project.synchronize("reviewer", user="rev") is False

    assert "id=c0ffee09" in before
    _assert_update_is_blocked(project, before, head)


def test_061_a_comment_of_the_user_goes_through_the_guard_of_the_merge(
    project: Project,
) -> None:
    project.change_statement(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake.\n"
        + _get_comment_block("c0ffee09", author="rev"),
        AUTHOR_ACTOR,
    )
    project.colleague_changes(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake hard.\nRATIONALE: Wet roads.\n",
    )

    assert project.synchronize("reviewer", user="rev") is True

    text = project.read()
    assert "brake hard" in text and text.count("id=c0ffee09") == 1
    assert project.get_parents() == 2


def test_062_the_update_in_the_background_gets_the_guard_of_the_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def guard(changes: Any) -> Optional[str]:
        del changes
        return None

    class FakeServer:
        start_url = "http://127.0.0.1:1/start"
        direct_url = "http://127.0.0.1:1/"
        is_bootstrapped = True
        # What a LocalServer keeps: the application, its context, its
        # committer and the Git service of that committer.
        _application = SimpleNamespace(
            state=SimpleNamespace(
                project_context=SimpleNamespace(
                    git_committer=SimpleNamespace(
                        service=SimpleNamespace(commit_guard=guard)
                    )
                )
            )
        )

        def set_bootstrap_listener(self, listener: Any) -> None:
            pass

        def start(self) -> None:
            pass

        def wait_until_ready(self) -> None:
            pass

        def stop(self) -> None:
            pass

    given: List[Any] = []

    def synchronize(folder: str, **options: Any) -> SyncOutcome:
        del folder
        given.append(options["commit_guard"])
        return SyncOutcome.UP_TO_DATE

    monkeypatch.setattr(project_servers, "synchronize_project", synchronize)
    manager = ProjectServerManager(
        server_factory=lambda *_: FakeServer(),
        settings_path=tmp_path / "settings.json",
        eviction_delay_seconds=0,
        sync_interval_seconds=3600.0,
    )

    manager.open("a", str(tmp_path))

    assert _wait_for(lambda: len(given) >= 1)
    manager.stop_all()
    assert given[0] is guard


def test_063_the_button_update_gives_the_guard_of_the_project(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project, role="reviewer"))
    project.change_statement(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake.\n"
        + _get_comment_block("c0ffee09", author="colleague"),
        AUTHOR_ACTOR,
    )
    project.colleague_changes(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake hard.\nRATIONALE: Wet roads.\n",
    )
    before = project.read()

    answer = client.post("/actions/git/sync")

    # The user is "jdupont": a comment under another name is refused.
    assert answer.status_code == 200
    assert answer.json()["state"] == "update_blocked"
    assert project.read() == before


def test_064_the_guard_of_the_merge_reads_a_document_as_the_writer_does(
    project: Project,
) -> None:
    # The last line of the value of REQ-2 has spaces at its end, which the
    # writer does not write back. The guard of the project reads the
    # document again with the writer, as it does for a commit, so the merge
    # of the comment of the user is not refused for that.
    padded = DOCUMENT.replace(
        "STATEMENT: The system shall steer.\n",
        "STATEMENT: >>>\nThe system shall steer.\nTo the left.   \n<<<\n",
    )
    project.colleague_sends({"doc.sdoc": padded})
    assert project.synchronize("author") is True
    project.queue.notified.clear()
    # The file of the user went through the writer: the spaces are gone.
    project.change_statement("left.   \n", "left.\n", AUTHOR_ACTOR)
    project.change_statement(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake.\n"
        + _get_comment_block("c0ffee09", author="rev"),
        AUTHOR_ACTOR,
    )
    project.colleague_changes(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake hard.\nRATIONALE: Wet roads.\n",
    )

    assert project.synchronize("reviewer", user="rev") is True

    assert project.get_parents() == 2
    assert project.read().count("id=c0ffee09") == 1


def _make_nodes(extension: str, *uids: str) -> str:
    """A document with one node for each UID, the statement of R-n is n."""
    if extension == "sdoc":
        return "[DOCUMENT]\nTITLE: Doc\n\n" + "".join(
            f"[REQUIREMENT]\nUID: {uid_}\nSTATEMENT: The node {uid_}.\n\n"
            for uid_ in uids
        )
    return "# Doc\n\nIntro.\n\n" + "".join(
        f"## {uid_}\n\n**UID**: {uid_}\n\n**Statement**: The node {uid_}.\n\n"
        for uid_ in uids
    )


def _get_note(extension: str, identifier: str, author: str) -> str:
    comment = format_comment(
        Comment(
            body="A remark.",
            id=identifier,
            author=author,
            date="2026-01-01T00:00:00Z",
        )
    )
    if extension == "sdoc":
        return f"COMMENT: >>>\n{comment}\n<<<\n"
    return f"\n**Comment**:\n\n{comment}\n"


def _commit_by_user(project: Project, name: str, text: str) -> None:
    (project.folder / name).write_text(text, encoding="utf-8")
    repo = Repo(project.folder)
    repo.index.add([name])
    repo.index.commit("Save", author=AUTHOR_ACTOR, committer=AUTHOR_ACTOR)
    repo.close()


def _prepare_a_comment_on_a_node_that_the_colleague_moves(
    project: Project, extension: str
) -> None:
    """The user comments R-2 in a, the colleague moves R-2 to b."""
    first, second = f"a.{extension}", f"b.{extension}"
    project.colleague_sends(
        {
            first: _make_nodes(extension, "R-1", "R-2", "R-3"),
            second: _make_nodes(extension, "B-1"),
        }
    )
    assert project.synchronize("author") is True
    project.queue.notified.clear()
    text = project.read(first)
    note = _get_note(extension, "c0ffee01", "rev")
    _commit_by_user(
        project,
        first,
        text.replace("The node R-2.\n", "The node R-2.\n" + note),
    )
    project.colleague_sends(
        {
            first: _make_nodes(extension, "R-1", "R-3"),
            second: _make_nodes(extension, "B-1", "R-2"),
        }
    )


@pytest.mark.parametrize("role", ["reader", "reviewer"])
@pytest.mark.parametrize("extension", ["sdoc", "md"])
def test_065_a_commenter_whose_node_moved_to_another_document_is_blocked(
    project: Project, role: str, extension: str
) -> None:
    # The first document alone looks like a removal of R-2, which would stay
    # removed with its comment. The other document has R-2: the comment of the
    # user has to wait for a person, and it is not dropped on the way.
    _prepare_a_comment_on_a_node_that_the_colleague_moves(project, extension)
    first, second = f"a.{extension}", f"b.{extension}"
    before = project.read(first)
    other = project.read(second)
    repo = Repo(project.folder)
    head = repo.head.commit.hexsha
    repo.close()

    assert project.synchronize(role, user="rev") is False

    assert "id=c0ffee01" in before
    _assert_update_is_blocked(project, project.read(), head)
    assert project.read(first) == before
    assert project.read(second) == other


@pytest.mark.parametrize("extension", ["sdoc", "md"])
def test_066_an_author_whose_node_moved_to_another_document_decides(
    project: Project, extension: str
) -> None:
    _prepare_a_comment_on_a_node_that_the_colleague_moves(project, extension)
    service = DesktopGitService(str(project.folder), GitAccess())

    assert project.synchronize("author", user="rev") is True

    assert service.is_operation_in_progress(str(project.folder))
    assert get_merge_key(service, str(project.folder)) != ""


@pytest.mark.parametrize("extension", ["sdoc", "md"])
def test_067_a_node_removed_from_the_project_stays_removed_for_a_commenter(
    project: Project, extension: str
) -> None:
    first = f"a.{extension}"
    project.colleague_sends(
        {first: _make_nodes(extension, "R-1", "R-2", "R-3")}
    )
    assert project.synchronize("author") is True
    project.queue.notified.clear()
    note = _get_note(extension, "c0ffee01", "rev")
    _commit_by_user(
        project,
        first,
        project.read(first).replace(
            "The node R-2.\n", "The node R-2.\n" + note
        ),
    )
    project.colleague_sends({first: _make_nodes(extension, "R-1", "R-3")})

    assert project.synchronize("reviewer", user="rev") is True

    assert project.read(first) == _make_nodes(extension, "R-1", "R-3")
    assert project.get_parents() == 2


@pytest.mark.parametrize("role", ["reader", "reviewer"])
def test_068_a_merge_without_the_guard_is_dropped_and_tried_again(
    project: Project, role: str
) -> None:
    # Same merge as test_061, which the guard lets through. With no guard to
    # ask (the project closed during the update, its server not started),
    # nothing is committed or sent, and nothing is marked: the next
    # synchronization, with the same heads, merges.
    project.change_statement(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake.\n"
        + _get_comment_block("c0ffee09", author="rev"),
        AUTHOR_ACTOR,
    )
    project.colleague_changes(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake hard.\nRATIONALE: Wet roads.\n",
    )
    before = project.read()
    repo = Repo(project.folder)
    head = repo.head.commit.hexsha
    repo.close()

    assert project.synchronize(role, user="rev", has_guard=False) is False

    service = DesktopGitService(str(project.folder), GitAccess())
    assert not service.is_operation_in_progress(str(project.folder))
    assert project.read() == before
    repo = Repo(project.folder)
    assert repo.head.commit.hexsha == head
    repo.close()
    assert project.runtime.blocked_heads is None
    assert project.runtime.sync_notice_state == ""
    assert project.runtime.sync_notice_text == ""
    assert project.queue.notified == []

    assert project.synchronize(role, user="rev") is True

    assert project.get_parents() == 2
    assert "Wet roads." in project.read()
    assert "c0ffee09" in project.read()


def test_069_a_user_who_decides_does_not_need_the_guard(
    project: Project,
) -> None:
    project.colleague_changes("shall brake", "shall brake softly")
    project.change_statement("shall steer", "shall steer left", AUTHOR_ACTOR)

    assert project.synchronize("author", has_guard=False) is True

    assert project.get_parents() == 2


def test_070_the_guard_of_a_project_server_is_found_by_the_names_it_reads(
    tmp_path: Path,
) -> None:
    # A real server: the names that _find_commit_guard reads one by one must
    # lead to the guard of the committer, or a renamed attribute would drop
    # the guard without a failing test.
    project = Project(tmp_path)
    config = create_desktop_project_config(
        input_path=str(project.folder),
        port=None,
        principal_provider=lambda: Principal(user="rev", role="reviewer"),
    )
    server = LocalServer(
        project_config=config,
        author_provider=lambda: AUTHOR,
        git_access=GitAccess(),
        send_queue=project.queue,  # type: ignore[arg-type]
    )
    server.start()
    try:
        server.wait_until_ready()
        guard = project_servers._find_commit_guard(server)  # noqa: SLF001
        application = server._application  # noqa: SLF001
        assert application is not None
        committer = application.state.project_context.git_committer

        assert guard is not None
        assert guard is committer.service.commit_guard
    finally:
        server.stop()
    # A server that is stopped has no application, so no guard.
    assert project_servers._find_commit_guard(server) is None  # noqa: SLF001


def _make_plain_node(extension: str, statement: str) -> str:
    """A node that has no MID and no UID."""
    if extension == "sdoc":
        return f"[TEXT]\nSTATEMENT: {statement}\n\n"
    return f"## Plain\n\n**Statement**: {statement}\n\n"


def _prepare_a_comment_on_a_node_that_the_colleague_changes(
    project: Project, extension: str, is_renamed: bool
) -> str:
    """
    The user comments a node; the colleague moves it to the end of the same
    document, with a new UID (case A of E4-2) or, for a node without MID and
    UID, with a changed text (case B). Returns the name of the document.
    """
    name = f"a.{extension}"
    header = _make_nodes(extension)
    parts = {
        uid_: _make_nodes(extension, uid_)[len(header) :]
        for uid_ in ("R-1", "R-2", "R-3", "R-4", "R-20")
    }
    kept = [parts["R-1"], parts["R-3"], parts["R-4"]]
    if is_renamed:
        target = parts["R-2"]
        before = [parts["R-1"], parts["R-2"], parts["R-3"], parts["R-4"]]
        moved = parts["R-20"]
        statement = "The node R-2.\n"
    else:
        target = _make_plain_node(extension, "Opening.")
        before = [parts["R-1"], target, parts["R-3"], parts["R-4"]]
        moved = _make_plain_node(extension, "Opening, changed.")
        statement = "Opening.\n"
    project.colleague_sends({name: header + "".join(before)})
    assert project.synchronize("author") is True
    project.queue.notified.clear()
    note = _get_note(extension, "c0ffee01", "rev")
    _commit_by_user(
        project,
        name,
        header
        + "".join(before).replace(
            target, target.replace(statement, statement + note)
        ),
    )
    project.colleague_sends({name: header + "".join(kept) + moved})
    return name


@pytest.mark.parametrize("role", ["reader", "reviewer"])
@pytest.mark.parametrize("extension", ["sdoc", "md"])
@pytest.mark.parametrize("is_renamed", [True, False])
def test_071_a_commenter_whose_node_was_changed_and_moved_is_blocked(
    project: Project, role: str, extension: str, is_renamed: bool
) -> None:
    name = _prepare_a_comment_on_a_node_that_the_colleague_changes(
        project, extension, is_renamed
    )
    before = project.read(name)
    repo = Repo(project.folder)
    head = repo.head.commit.hexsha
    repo.close()

    assert project.synchronize(role, user="rev") is False

    assert "id=c0ffee01" in before
    _assert_update_is_blocked(project, project.read(), head)
    assert project.read(name) == before


@pytest.mark.parametrize("extension", ["sdoc", "md"])
@pytest.mark.parametrize("is_renamed", [True, False])
def test_072_an_author_whose_node_was_changed_and_moved_decides(
    project: Project, extension: str, is_renamed: bool
) -> None:
    _prepare_a_comment_on_a_node_that_the_colleague_changes(
        project, extension, is_renamed
    )
    service = DesktopGitService(str(project.folder), GitAccess())

    assert project.synchronize("author", user="rev") is True

    assert service.is_operation_in_progress(str(project.folder))


@pytest.mark.parametrize("extension", ["sdoc", "md"])
def test_073_the_documents_are_read_once_for_a_commenter_with_two_conflicts(
    project: Project, extension: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The merge of each document and the choice of the text of the colleague
    # read the commits of the two sides once, not once for each document and
    # each step.
    reads: List[str] = []
    read = sync_service._read_commit_identities  # noqa: SLF001

    def count_reads(repo: Repo, revision: str) -> Dict[str, Set[str]]:
        reads.append(revision)
        return read(repo, revision)

    monkeypatch.setattr(sync_service, "_read_commit_identities", count_reads)
    first, second = f"a.{extension}", f"b.{extension}"
    project.colleague_sends(
        {
            first: _make_nodes(extension, "R-1"),
            second: _make_nodes(extension, "B-1"),
        }
    )
    assert project.synchronize("author") is True
    project.queue.notified.clear()
    for name_, uid_ in ((first, "R-1"), (second, "B-1")):
        _commit_by_user(
            project,
            name_,
            project.read(name_).replace(
                f"The node {uid_}.", f"The node {uid_}, by the user."
            ),
        )
    project.colleague_sends(
        {
            first: _make_nodes(extension, "R-1").replace(
                "The node R-1.", "The node R-1, by the colleague."
            ),
            second: _make_nodes(extension, "B-1").replace(
                "The node B-1.", "The node B-1, by the colleague."
            ),
        }
    )

    assert project.synchronize("reviewer", user="rev") is True

    assert len(reads) == 2
    assert "by the colleague" in project.read(first)
    assert "by the colleague" in project.read(second)


# The state of the project that an update leaves behind, in the profile.


def _get_head(project: Project) -> str:
    repo = Repo(project.folder)
    try:
        return str(repo.head.commit.hexsha)
    finally:
        repo.close()


def _read_kept(project: Project) -> Optional[LastUpdate]:
    return read_last_update(str(project.folder))


def _keep_as_looked_at(project: Project) -> LastUpdate:
    """A state that the user looked at: only an update may replace it."""
    folder = str(project.folder)
    head = _get_head(project)
    remember_update(folder, head)
    record = read_last_update(folder)
    assert record is not None
    mark_viewed(folder, record.commit)
    record = read_last_update(folder)
    assert record is not None
    assert record.viewed is True
    return record


def test_074_a_fast_forward_remembers_the_commit_before(
    project: Project,
) -> None:
    head = _get_head(project)
    assert _read_kept(project) is None
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize() is True

    record = _read_kept(project)
    assert record is not None
    assert record.commit == head
    assert record.commit != _get_head(project)
    assert record.viewed is False
    assert record.get_date_text() != ""


def test_075_a_state_that_was_not_looked_at_stays_through_the_next_updates(
    project: Project,
) -> None:
    first_head = _get_head(project)
    project.colleague_changes("shall steer", "shall steer left")
    project.synchronize()
    first = _read_kept(project)
    assert first is not None and first.commit == first_head

    # A second update that nobody looked at: both are in the comparison.
    project.colleague_changes("shall steer left", "shall steer left now")
    assert project.synchronize() is True
    assert _read_kept(project) == first
    # Nothing to bring changes nothing either.
    assert project.synchronize() is False
    assert _read_kept(project) == first

    # After a look, the page opens again the same way until the next update.
    mark_viewed(str(project.folder), first_head)
    viewed = _read_kept(project)
    assert viewed is not None and viewed.viewed is True
    assert project.synchronize() is False
    assert _read_kept(project) == viewed

    # The next update keeps the state before it, and only it.
    third_head = _get_head(project)
    project.colleague_changes("shall steer left now", "shall steer right")
    assert project.synchronize() is True
    replaced = _read_kept(project)
    assert replaced is not None
    assert replaced.commit == third_head
    assert replaced.viewed is False


def test_076_a_merge_without_a_question_remembers_the_commit_before(
    project: Project,
) -> None:
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    head = _get_head(project)
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize("author") is True

    record = _read_kept(project)
    assert project.get_parents() == 2
    assert record is not None
    assert record.commit == head
    assert record.commit != _get_head(project)


def test_077_a_merge_that_waits_remembers_nothing_until_it_is_resolved(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project))
    runtime = get_project_runtime(str(project.folder))
    _make_conflict_with_runtime(project, runtime)
    # While the merge is in progress, HEAD is still the commit of the user.
    head = _get_head(project)
    assert _read_kept(project) is None
    choices = _read_choices(_get_conflict_regions(client))

    answer = client.post(
        "/actions/git/sync/resolve",
        data={
            "file": "doc.sdoc",
            "texts": json.dumps(
                {
                    region_: texts_["server"]
                    for region_, texts_ in choices.items()
                }
            ),
        },
    )

    assert answer.status_code == 200, answer.text
    record = _read_kept(project)
    assert record is not None
    assert record.commit == head
    assert record.commit != _get_head(project)
    assert record.viewed is False
    runtime.leases.close()


def test_078_an_abandoned_blocked_dropped_or_deferred_update_keeps_the_record(
    tmp_path: Path,
) -> None:
    def create_project(name: str) -> Project:
        root = tmp_path / name
        root.mkdir()
        return Project(root)

    # Abandoned (the model of test_018).
    abandoned = create_project("abandoned")
    client = TestClient(_create_application(abandoned))
    runtime = get_project_runtime(str(abandoned.folder))
    _make_conflict_with_runtime(abandoned, runtime)
    kept = _keep_as_looked_at(abandoned)
    assert client.post("/actions/git/sync/abort").status_code == 200
    assert _read_kept(abandoned) == kept
    runtime.leases.close()

    # Blocked (the model of test_058).
    blocked = create_project("blocked")
    blocked.colleague_sends(
        {"doc.sdoc": DOCUMENT + "\n[TEXT]\nSTATEMENT: Intro.\n"}
    )
    assert blocked.synchronize("author") is True
    blocked.change_statement(
        "STATEMENT: Intro.\n",
        "STATEMENT: Intro.\n" + _get_comment_block("c0ffee01"),
        AUTHOR_ACTOR,
    )
    blocked.colleague_changes(
        "STATEMENT: Intro.\n", "STATEMENT: Intro, changed.\n"
    )
    kept = _keep_as_looked_at(blocked)
    assert blocked.synchronize("reader") is False
    assert blocked.runtime.sync_notice_state == "update_blocked"
    assert _read_kept(blocked) == kept

    # Dropped, with no guard to ask (the model of test_068).
    dropped = create_project("dropped")
    dropped.change_statement(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake.\n"
        + _get_comment_block("c0ffee09", author="rev"),
        AUTHOR_ACTOR,
    )
    dropped.colleague_changes(
        "STATEMENT: The system shall brake.\n",
        "STATEMENT: The system shall brake hard.\nRATIONALE: Wet roads.\n",
    )
    kept = _keep_as_looked_at(dropped)
    assert dropped.synchronize("reader", user="rev", has_guard=False) is False
    assert _read_kept(dropped) == kept

    # Deferred, with nothing kept before (the model of test_007).
    deferred = create_project("deferred")
    deferred.colleague_changes("shall steer", "shall steer left")
    deferred.runtime.leases.renew("page-1")
    with pytest.raises(UpdateDeferredError):
        deferred.synchronize()
    assert _read_kept(deferred) is None
    deferred.runtime.leases.close()


@pytest.mark.parametrize("role", ["reader", "reviewer"])
def test_079_a_merge_for_a_commenter_remembers_the_commit_before(
    project: Project, role: str
) -> None:
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall brake", "shall brake softly")
    head = _get_head(project)

    assert project.synchronize(role) is True

    assert "brake softly" in project.read()
    record = _read_kept(project)
    assert record is not None
    assert record.commit == head
    assert record.viewed is False


def test_080_the_update_window_offers_what_changed_after_a_change_only(
    tmp_path: Path,
) -> None:
    project = Project(tmp_path)
    client = TestClient(_create_application(project))
    runtime = get_project_runtime(str(project.folder))
    project.colleague_changes("shall steer", "shall steer left")

    changed = client.post("/actions/git/sync")
    nothing = client.post("/actions/git/sync")
    asked = client.get("/actions/git/sync_dialog").text
    resolved = client.get("/actions/git/sync_dialog?merged=1&pushed=0").text

    assert changed.json()["state"] == "updated"
    assert changed.json()["changes"] is True
    assert nothing.json()["state"] == "up_to_date"
    assert nothing.json()["changes"] is False
    assert re.search(r'data-testid="update-changes"[^>]* hidden', asked)
    assert not re.search(r'data-testid="update-changes"[^>]* hidden', resolved)
    assert 'href="/diff?left_revision=previous"' in asked
    assert 'href="/diff?left_revision=previous"' in resolved
    for page_ in (asked, resolved):
        words = BANNED_WORDS.findall(_get_visible_text(page_))
        assert words == [], words
        assert "See what changed" in _get_visible_text(page_)
    runtime.leases.close()


def test_081_a_failure_of_the_kept_state_check_never_stops_an_update(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    project.colleague_changes("shall steer", "shall steer left")
    project.synchronize()
    first = _read_kept(project)
    assert first is not None

    def fail(*_: object) -> bool:
        raise RuntimeError("Git is gone")

    monkeypatch.setattr(DesktopGitService, "is_in_history", fail)
    project.colleague_changes("shall steer left", "shall steer right")

    assert project.synchronize() is True
    assert _read_kept(project) == first
    assert "shall steer right" in (project.folder / "doc.sdoc").read_text(
        encoding="utf-8"
    )


def _fail_to_remember(*_: object, **__: object) -> None:
    raise RuntimeError("The profile cannot be written")


def test_082_a_failure_to_keep_the_state_never_stops_a_fast_forward(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(project_sync, "remember_update", _fail_to_remember)
    revision = project.runtime.revision
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize() is True

    assert "shall steer left" in project.read()
    assert project.runtime.revision > revision
    assert project.rebuilt == ["rebuilt"]
    assert _read_kept(project) is None


def test_083_a_failure_to_keep_the_state_never_stops_a_merge(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(project_sync, "remember_update", _fail_to_remember)
    revision = project.runtime.revision
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall steer", "shall steer left")

    assert project.synchronize("author") is True

    assert project.get_parents() == 2
    assert "shall steer left" in project.read()
    assert "shall brake hard" in project.read()
    assert project.runtime.revision > revision
    assert project.rebuilt == ["rebuilt"]
    assert len(project.queue.notified) == 1
    assert _read_kept(project) is None
