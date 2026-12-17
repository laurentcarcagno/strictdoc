"""
The banner of the new editions of the dependencies and the move to the next
edition, on the server: the roles, the files that the move writes, its commit,
the suspect links that it makes, and what the move does when it fails.
"""

import json
import os
import re
import subprocess
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from strictdoc.commands.server_config import ServerCommandConfig
from strictdoc.core.project_config import (
    ProjectConfig,
    ProjectConfigLoader,
    ProjectFeature,
)
from strictdoc.features.dependencies import edition_switch
from strictdoc.features.dependencies.dependency_file import (
    DEPENDENCIES_FILE_NAME,
    Dependency,
    DependencyFile,
    DependencyLoad,
    save_dependencies,
)
from strictdoc.features.dependencies.edition_fetch import DependencyFetch
from strictdoc.features.dependencies.edition_updates import (
    CheckFailure,
    DependencyRefresh,
    EditionCheck,
    EditionCheckFailure,
)
from strictdoc.features.dependencies.locations import (
    CURRENT_FILE_NAME,
    get_dependency_cache_root,
    get_edition_path,
)
from strictdoc.features.dependencies.update_state import (
    EditionUpdate,
    get_edition_updates_path,
    write_edition_updates,
)
from strictdoc.features.desktop.local_server import give_principal_provider
from strictdoc.features.export.export_action import ExportAction
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.git_config.git_service import (
    GitService,
    GitServiceError,
)
from strictdoc.features.git_sync import router as git_sync_router
from strictdoc.features.hierarchy.suspect import Baseline
from strictdoc.features.roles.principal import Principal
from strictdoc.features.roles.route_roles import ROUTE_ROLES
from strictdoc.helpers.exception import StrictDocException
from strictdoc.server import app as server_app
from strictdoc.server.app import create_app
from strictdoc.server.project_context import ProjectContext
from tests.support.hierarchy_fixture import (
    ADMIN,
    AUTHOR,
    PROXY,
    READER,
    REVIEWER,
    ROLE_GROUPS,
    as_user,
)

SYSTEM = Dependency(
    alias="SYS",
    project="Satellites/SYS",
    document="SYS-SPEC",
    edition="B",
)
CANDIDATE = replace(SYSTEM, edition="C")
FIRST_COMMIT = "a" * 40
SECOND_COMMIT = "b" * 40
PUBLISHER = as_user("t-publishers", "paul")
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|merge|"
    r"merged|branch|origin|repository|rebase|tag|tags|sha)\b",
    re.IGNORECASE,
)
UPSTREAM_B = """[DOCUMENT]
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
# C changes the statement of REQ-001 and nothing else.
UPSTREAM_C = UPSTREAM_B.replace("shall work.", "shall work well.")
SOFTWARE = """[DOCUMENT]
TITLE: Software

[REQUIREMENT]
UID: SW-1
TITLE: One
STATEMENT: One.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-001

[REQUIREMENT]
UID: SW-2
TITLE: Two
STATEMENT: Two.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-002

[REQUIREMENT]
UID: LOCAL-1
TITLE: Local
STATEMENT: Local.
RELATIONS:
- TYPE: Parent
  VALUE: SW-1
"""
ROLES = {**ROLE_GROUPS, "publisher": ["t-publishers"]}


@dataclass
class _Env:
    client: TestClient
    config: ProjectConfig
    root: Path
    input_path: Path
    cache_root: str
    application: Any

    @property
    def dependencies_file(self) -> Path:
        return self.input_path / DEPENDENCIES_FILE_NAME

    @property
    def baseline_file(self) -> Path:
        return self.input_path / "trace_baseline.json"

    @property
    def context(self) -> ProjectContext:
        context: ProjectContext = self.application.state.project_context
        return context

    def get_followed_edition(self) -> str:
        """The edition of SYS that the index of the server holds."""
        state = self.context.export_action.traceability_index.dependency_state
        editions = [
            external_.dependency.edition
            for external_ in state.external_documents.values()
        ]
        assert len(editions) == 1
        return editions[0]

    def git(self, *arguments: str) -> str:
        return _git(self.root, *arguments)

    def count_commits(self) -> int:
        return int(self.git("rev-list", "--count", "HEAD"))

    def banner(self, headers: Dict[str, str]) -> str:
        response = self.client.get("/dependencies/banner", headers=headers)
        assert response.status_code == 200, response.text
        return response.text

    def switch(
        self,
        headers: Dict[str, str],
        edition: str = "C",
        alias: str = "SYS",
    ) -> Any:
        return self.client.post(
            "/actions/dependencies/next_edition",
            data={"alias": alias, "edition": edition},
            headers=headers,
            follow_redirects=False,
        )


@pytest.fixture(autouse=True)
def isolate_the_computer(
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    machine = tmp_path_factory.mktemp("machine")
    home = machine / "home"
    home.mkdir()
    (home / ".gitconfig").write_text("")
    for name_, folder_ in {
        "HOME": home,
        "USERPROFILE": home,
        "XDG_CONFIG_HOME": machine / "config",
        "XDG_CACHE_HOME": machine / "cache",
        "XDG_DATA_HOME": machine / "data",
    }.items():
        folder_.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name_, str(folder_))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def _git(cwd: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@t", *arguments],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _put_edition(
    cache_root: str, dependency: Dependency, commit: str, text: str
) -> Path:
    edition_path = Path(get_edition_path(cache_root, dependency))
    tree_path = edition_path / commit
    tree_path.mkdir(parents=True, exist_ok=True)
    (tree_path / "system.sdoc").write_text(text, encoding="utf8")
    (edition_path / CURRENT_FILE_NAME).write_text(commit, encoding="utf8")
    return tree_path


def _setup(
    root: Path,
    *,
    suspect: bool = True,
    baseline: Optional[Dict[str, str]] = None,
    desktop: bool = False,
    desktop_role: str = "publisher",
    proposal: bool = True,
    with_git: bool = True,
) -> _Env:
    """
    A project in a Git repository that follows the edition B of SYS-SPEC. The
    cache holds B and the edition C that the upstream project offers.
    """
    project_root = root / "project"
    input_path = project_root / "input"
    input_path.mkdir(parents=True)
    (input_path / "software.sdoc").write_text(SOFTWARE, encoding="utf8")
    save_dependencies(str(input_path), DependencyFile((SYSTEM,)))
    if baseline is not None:
        Baseline(baseline).save(str(input_path / "trace_baseline.json"))
    server_config = ServerCommandConfig(
        debug=False,
        command="server",
        input_path=str(input_path),
        output_path=str(root / "output"),
        config=None,
        reload=False,
        host="127.0.0.1",
        port=8001,
    )
    config: ProjectConfig = ProjectConfigLoader.load_using_server_config(
        server_config
    )
    cache_root = get_dependency_cache_root(os.path.abspath(config.output_dir))
    _put_edition(cache_root, SYSTEM, FIRST_COMMIT, UPSTREAM_B)
    _put_edition(cache_root, CANDIDATE, SECOND_COMMIT, UPSTREAM_C)
    if proposal:
        write_edition_updates(cache_root, [EditionUpdate(SYSTEM, "C")])
    config.suspect_links = suspect
    config.input_documents_editable = True
    if with_git:
        _git(project_root, "init", "-q", "-b", "main")
        _git(project_root, "add", "-A")
        _git(project_root, "commit", "-q", "-m", "init")
        config.project_features.append(ProjectFeature.GIT)
        config.git = GitConfig(push_on_tag=False)
    if desktop:
        config.enable_desktop_mode(
            lambda: Principal(
                user="paul",
                subject="paul",
                email="paul@example.org",
                role=desktop_role,
            )
        )
    else:
        config.auth_mode = "proxy"
        config.trusted_proxies = ["10.89.2.0/24"]
        config.roles = ROLES
    config.audit_dir = str(root / "audit")
    application = create_app(project_config=config)
    if desktop:
        assert config.principal_provider is not None
        give_principal_provider(application, config.principal_provider)
    client = TestClient(
        application, client=PROXY, raise_server_exceptions=False
    )
    return _Env(
        client, config, project_root, input_path, cache_root, application
    )


@pytest.fixture(name="env")
def fixture_env(tmp_path: Path) -> _Env:
    return _setup(tmp_path)


def test_651_every_role_reads_the_banner_and_the_move_is_offered_to_two(
    env: _Env,
) -> None:
    for headers_ in (READER, REVIEWER, AUTHOR):
        banner = env.banner(headers_)
        assert 'data-testid="dependency-banner"' in banner
        assert (
            "New edition C of SYS-SPEC (dependency SYS): 1 parent "
            "requirement changed." in banner
        )
        assert 'data-testid="dependency-switch-action"' not in banner
        assert 'data-testid="dependency-switch-refused"' in banner
    for headers_ in (PUBLISHER, ADMIN):
        banner = env.banner(headers_)
        assert 'data-testid="dependency-switch-action"' in banner
        assert "Move to edition C" in banner
        assert 'data-testid="dependency-switch-refused"' not in banner
        assert 'name="alias" value="SYS"' in banner
        assert 'name="edition" value="C"' in banner
    assert env.client.get("/dependencies/banner").status_code in (401, 403)


def test_651_nothing_is_shown_without_a_proposal(tmp_path: Path) -> None:
    env = _setup(tmp_path, proposal=False)

    assert env.banner(ADMIN) == ""


def test_652_an_invalid_file_gives_its_errors_and_no_button(
    env: _Env,
) -> None:
    env.dependencies_file.write_text(
        json.dumps(
            {
                "version": 1,
                "dependencies": [
                    {
                        "alias": "<b>x</b>",
                        "project": "Satellites/SYS",
                        "document": "SYS-SPEC",
                        "edition": "B",
                    }
                ],
            }
        ),
        encoding="utf8",
    )

    banner = env.banner(ADMIN)

    assert 'data-testid="dependency-file-invalid"' in banner
    assert 'data-testid="dependency-file-error"' in banner
    assert "no dependency is loaded until it is corrected" in banner
    assert "<b>x</b>" not in banner
    assert "&lt;b&gt;" in banner
    assert 'data-testid="dependency-notice"' not in banner
    assert 'data-testid="dependency-switch-action"' not in banner


def test_653_a_publisher_moves_to_the_new_edition(env: _Env) -> None:
    before_lines = env.dependencies_file.read_text("utf8").splitlines()
    before_commits = env.count_commits()

    response = env.switch(PUBLISHER)

    assert response.status_code == 303
    assert response.headers["location"] == "/suspect_links"
    after_lines = env.dependencies_file.read_text("utf8").splitlines()
    assert len(after_lines) == len(before_lines)
    changed = [
        (before_, after_)
        for before_, after_ in zip(before_lines, after_lines)
        if before_ != after_
    ]
    assert len(changed) == 1
    assert '"edition": "B"' in changed[0][0]
    assert '"edition": "C"' in changed[0][1]
    assert env.count_commits() == before_commits + 1
    assert env.git("log", "-1", "--format=%s") == (
        "feat(doc): follow SYS-SPEC/C for SYS"
    )
    assert sorted(
        env.git("show", "--name-only", "--format=", "HEAD").splitlines()
    ) == ["input/strictdoc_dependencies.json", "input/trace_baseline.json"]
    assert env.git("status", "--porcelain", "--", "input") == ""
    page = env.client.get("/suspect_links", headers=ADMIN).text
    assert re.search(r">SW-1</a>", page)
    assert not re.search(r">SW-2</a>", page)
    assert not re.search(r">LOCAL-1</a>", page)
    document = env.client.get("/input/software.html", headers=ADMIN).text
    assert 'data-testid="suspect-badge"' in document
    assert "Suspect: SYS:REQ-001" in document
    assert 'class="dependency_banner"' not in page
    assert env.banner(ADMIN) == ""


def test_654_the_other_roles_are_refused(env: _Env) -> None:
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    for headers_ in (READER, REVIEWER, AUTHOR):
        response = env.switch(headers_)

        assert response.status_code == 403
    assert env.dependencies_file.read_bytes() == before
    assert not env.baseline_file.exists()
    assert env.count_commits() == commits


@pytest.mark.parametrize("headers", [READER, REVIEWER, AUTHOR])
def test_654_b_the_route_checks_the_role_when_the_table_lets_it_pass(
    env: _Env, headers: Dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(
        ROUTE_ROLES, ("POST", "/actions/dependencies/next_edition"), "reader"
    )
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    response = env.switch(headers)

    assert response.status_code == 403
    assert "needs the role of publisher or administrator" in response.text
    assert env.dependencies_file.read_bytes() == before
    assert not env.baseline_file.exists()
    assert env.count_commits() == commits


@pytest.mark.parametrize("role", ["reader", "reviewer", "author"])
def test_654_c_on_the_desktop_the_other_roles_are_refused_too(
    tmp_path: Path, role: str
) -> None:
    env = _setup(tmp_path, desktop=True, desktop_role=role)
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    response = env.switch({})

    assert response.status_code == 403
    assert env.dependencies_file.read_bytes() == before
    assert not env.baseline_file.exists()
    assert env.count_commits() == commits


def test_654_d_two_moves_at_the_same_time_make_one_commit(env: _Env) -> None:
    commits = env.count_commits()
    statuses: List[int] = []
    barrier = threading.Barrier(2)

    def move() -> None:
        barrier.wait(30)
        statuses.append(env.switch(PUBLISHER).status_code)

    threads = [threading.Thread(target=move) for _ in range(2)]
    for thread_ in threads:
        thread_.start()
    for thread_ in threads:
        thread_.join(60)

    # The second one reads the file that the first one wrote: the edition that
    # it asks for is no longer the one that is offered.
    assert sorted(statuses) == [303, 409]
    assert env.count_commits() == commits + 1
    assert env.git("status", "--porcelain") == ""
    entries = json.loads(env.dependencies_file.read_text("utf8"))
    assert [entry_["edition"] for entry_ in entries["dependencies"]] == ["C"]


def test_655_an_invalid_file_is_not_written(env: _Env) -> None:
    env.dependencies_file.write_text("{", encoding="utf8")
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    response = env.switch(PUBLISHER)

    assert response.status_code == 409
    assert "The file of the dependencies is invalid" in response.text
    assert 'data-testid="dependency-result-message"' in response.text
    assert env.dependencies_file.read_bytes() == before
    assert not env.baseline_file.exists()
    assert env.count_commits() == commits


def test_656_an_edition_that_is_not_offered_or_not_there_is_refused(
    env: _Env,
) -> None:
    before = env.dependencies_file.read_bytes()

    assert env.switch(PUBLISHER, edition="D").status_code == 409
    assert env.switch(PUBLISHER, alias="OTH").status_code == 404
    # The tree of the offered edition is not in the cache.
    (
        Path(get_edition_path(env.cache_root, CANDIDATE)) / CURRENT_FILE_NAME
    ).unlink()
    response = env.switch(PUBLISHER)
    assert response.status_code == 409
    assert "has not been fetched yet" in response.text
    # No proposal at all.
    os.unlink(get_edition_updates_path(env.cache_root))
    response = env.switch(PUBLISHER)
    assert response.status_code == 409
    assert "is no longer proposed" in response.text
    assert env.dependencies_file.read_bytes() == before
    assert not env.baseline_file.exists()


def test_657_a_commit_that_fails_puts_both_files_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _setup(tmp_path, baseline={"SW-2 < SYS:REQ-002": "0" * 40})
    # The reviewed state of every link, as the index has them now.
    response = env.client.post("/actions/suspect/baseline", headers=ADMIN)
    assert response.status_code in (200, 303)
    env.git("add", "-A")
    env.git("commit", "-q", "-m", "baseline")
    before = env.dependencies_file.read_bytes()
    baseline_before = env.baseline_file.read_bytes()
    commits = env.count_commits()

    def refuse(*_arguments: Any, **_keywords: Any) -> bool:
        raise GitServiceError("The commit failed.")

    monkeypatch.setattr(GitService, "commit_paths", refuse)

    response = env.switch(PUBLISHER)

    assert response.status_code == 500
    assert "nothing is changed" in response.text
    assert env.dependencies_file.read_bytes() == before
    assert env.baseline_file.read_bytes() == baseline_before
    assert env.count_commits() == commits
    assert env.git("status", "--porcelain") == ""
    assert env.get_followed_edition() == "B"
    assert 'data-testid="dependency-notice"' in env.banner(ADMIN)


def test_657_a_commit_that_fails_leaves_no_new_baseline(
    env: _Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = env.dependencies_file.read_bytes()

    def refuse(*_arguments: Any, **_keywords: Any) -> bool:
        raise GitServiceError("The commit failed.")

    monkeypatch.setattr(GitService, "commit_paths", refuse)

    assert env.switch(PUBLISHER).status_code == 500

    assert env.dependencies_file.read_bytes() == before
    assert not env.baseline_file.exists()


def test_657_a_write_that_fails_puts_the_other_file_back(
    env: _Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()
    save = edition_switch.save_dependencies

    def write_then_fail(project_root: str, dependencies: Any) -> Any:
        save(project_root, dependencies)
        raise OSError("The disk is full.")

    monkeypatch.setattr(edition_switch, "save_dependencies", write_then_fail)

    response = env.switch(PUBLISHER)

    assert response.status_code == 500
    assert "The change cannot be saved" in response.text
    assert env.dependencies_file.read_bytes() == before
    assert not env.baseline_file.exists()
    assert env.count_commits() == commits


def test_657_any_failure_after_the_write_puts_both_files_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _setup(tmp_path, baseline={"SW-2 < SYS:REQ-002": "0" * 40})
    # The reviewed state of every link, as the index has them now.
    response = env.client.post("/actions/suspect/baseline", headers=ADMIN)
    assert response.status_code in (200, 303)
    env.git("add", "-A")
    env.git("commit", "-q", "-m", "baseline")
    before = env.dependencies_file.read_bytes()
    baseline_before = env.baseline_file.read_bytes()
    commits = env.count_commits()

    def refuse(*_arguments: Any, **_keywords: Any) -> bool:
        raise RuntimeError("Git broke.")

    with monkeypatch.context() as patch:
        patch.setattr(GitService, "commit_paths", refuse)
        response = env.switch(PUBLISHER)

    assert response.status_code == 500
    assert env.dependencies_file.read_bytes() == before
    assert env.baseline_file.read_bytes() == baseline_before
    assert env.count_commits() == commits
    assert env.git("status", "--porcelain") == ""

    save = edition_switch.save_dependencies

    def write_then_fail(project_root: str, dependencies: Any) -> Any:
        save(project_root, dependencies)
        raise ValueError("The text is not valid.")

    with monkeypatch.context() as patch:
        patch.setattr(edition_switch, "save_dependencies", write_then_fail)
        response = env.switch(PUBLISHER)

    assert response.status_code == 500
    assert env.dependencies_file.read_bytes() == before
    assert env.baseline_file.read_bytes() == baseline_before
    assert env.git("status", "--porcelain") == ""


def test_657_a_project_without_a_folder_refuses_with_the_same_status(
    env: _Env,
) -> None:
    env.config.input_paths = []

    response = env.switch(PUBLISHER)

    assert response.status_code == 500
    assert "The dependencies cannot be managed here." in response.text


def test_657_a_baseline_that_cannot_be_written_changes_nothing(
    env: _Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = env.dependencies_file.read_bytes()

    def refuse(_self: Baseline, _path: str) -> None:
        raise OSError("The disk is full.")

    monkeypatch.setattr(Baseline, "save", refuse)

    assert env.switch(PUBLISHER).status_code == 500

    assert env.dependencies_file.read_bytes() == before
    assert not env.baseline_file.exists()


def test_657_a_project_that_the_new_edition_cannot_build_changes_nothing(
    env: _Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()
    build_index = ExportAction.build_index

    def build_unless_followed(self: ExportAction) -> Any:
        if b'"edition": "C"' in env.dependencies_file.read_bytes():
            raise StrictDocException("The edition C breaks the project.")
        return build_index(self)

    monkeypatch.setattr(ExportAction, "build_index", build_unless_followed)

    response = env.switch(PUBLISHER)

    assert response.status_code == 500
    assert "nothing is changed" in response.text
    assert "The edition C breaks the project." in response.text
    assert env.dependencies_file.read_bytes() == before
    assert not env.baseline_file.exists()
    assert env.count_commits() == commits
    assert env.git("status", "--porcelain") == ""
    # The index is the one of the edition that is still followed.
    assert env.get_followed_edition() == "B"
    assert 'data-testid="dependency-notice"' in env.banner(ADMIN)


def test_657_a_failure_of_the_export_after_the_build_changes_nothing(
    env: _Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()
    export = ExportAction.export

    def export_unless_followed(self: ExportAction) -> Any:
        if b'"edition": "C"' in env.dependencies_file.read_bytes():
            raise OSError("The disk is full.")
        return export(self)

    monkeypatch.setattr(ExportAction, "export", export_unless_followed)

    response = env.switch(PUBLISHER)

    assert response.status_code == 500
    assert "nothing is changed" in response.text
    # The text of an error that is not the project's is not shown.
    assert "The disk is full." not in response.text
    assert env.dependencies_file.read_bytes() == before
    assert env.count_commits() == commits
    assert env.git("status", "--porcelain") == ""
    # The build went through with the new edition: the index is built again
    # with the files that were put back.
    assert env.get_followed_edition() == "B"


def test_657_a_baseline_that_cannot_be_read_refuses_the_move(
    env: _Env,
) -> None:
    env.baseline_file.write_text("not a baseline", encoding="utf8")
    before = env.dependencies_file.read_bytes()

    response = env.switch(PUBLISHER)

    assert response.status_code == 409
    assert "reviewed state of the links cannot be read" in response.text
    assert env.dependencies_file.read_bytes() == before
    assert env.baseline_file.read_text("utf8") == "not a baseline"


def test_658_without_the_suspect_links_the_baseline_is_not_touched(
    tmp_path: Path,
) -> None:
    env = _setup(tmp_path, suspect=False)
    assert 'data-testid="dependency-links-not-marked"' in env.banner(ADMIN)

    response = env.switch(PUBLISHER)

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert not env.baseline_file.exists()
    assert env.git("show", "--name-only", "--format=", "HEAD").splitlines() == [
        "input/strictdoc_dependencies.json"
    ]
    assert 'data-testid="dependency-links-not-marked"' not in env.banner(ADMIN)


def test_659_the_first_move_records_every_link_as_it_was(env: _Env) -> None:
    assert not env.baseline_file.exists()

    assert env.switch(PUBLISHER).status_code == 303

    entries = json.loads(env.baseline_file.read_text("utf8"))
    assert sorted(entries) == [
        "LOCAL-1 < SW-1",
        "SW-1 < SYS:REQ-001",
        "SW-2 < SYS:REQ-002",
    ]
    page = env.client.get("/suspect_links", headers=ADMIN).text
    assert "1 suspect link(s)" in page
    assert not re.search(r">LOCAL-1</a>", page)


def test_659_a_link_that_is_suspect_stays_suspect(tmp_path: Path) -> None:
    env = _setup(tmp_path, baseline={"SW-1 < SYS:REQ-001": "0" * 40})

    assert env.switch(PUBLISHER).status_code == 303

    entries = json.loads(env.baseline_file.read_text("utf8"))
    assert entries["SW-1 < SYS:REQ-001"] == "0" * 40
    assert "SW-2 < SYS:REQ-002" in entries
    assert "1 suspect link(s)" in (
        env.client.get("/suspect_links", headers=ADMIN).text
    )


def test_660_a_merge_that_waits_refuses_the_move(env: _Env) -> None:
    head = env.git("rev-parse", "HEAD")
    git_directory = env.root / ".git"
    (git_directory / "MERGE_HEAD").write_text(head + "\n", encoding="utf8")
    before = env.dependencies_file.read_bytes()

    response = env.switch(PUBLISHER)

    assert response.status_code == 423
    assert env.dependencies_file.read_bytes() == before
    assert not env.baseline_file.exists()


def test_661_the_server_looks_for_new_editions_when_it_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _setup(tmp_path)
    calls: List[Any] = []
    rebuilds: List[bool] = []

    def refresh(*arguments: Any) -> DependencyRefresh:
        calls.append(arguments)
        return _create_refresh(has_changed=True)

    monkeypatch.setattr(server_app, "refresh_web_dependencies", refresh)
    monkeypatch.setattr(
        ProjectContext,
        "rebuild_index",
        lambda _self, _lock_manager: rebuilds.append(True),
    )

    with TestClient(env.application, client=PROXY):
        _join_refresh_thread()

    assert calls == [
        (
            str(env.input_path),
            os.path.abspath(env.config.output_dir),
            env.config.git,
        )
    ]
    assert rebuilds == [True]


def test_661_nothing_is_looked_for_without_a_file_or_when_nothing_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _setup(tmp_path)
    calls: List[Any] = []
    rebuilds: List[bool] = []

    def refresh(*arguments: Any) -> DependencyRefresh:
        calls.append(arguments)
        return _create_refresh(has_changed=False)

    monkeypatch.setattr(server_app, "refresh_web_dependencies", refresh)
    monkeypatch.setattr(
        ProjectContext,
        "rebuild_index",
        lambda _self, _lock_manager: rebuilds.append(True),
    )
    with TestClient(env.application, client=PROXY):
        _join_refresh_thread()
    assert len(calls) == 1
    assert rebuilds == []

    calls.clear()
    env.dependencies_file.unlink()
    with TestClient(env.application, client=PROXY):
        _join_refresh_thread()
    assert calls == []


def test_661_a_failure_of_the_search_stops_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _setup(tmp_path)

    def refresh(*_arguments: Any) -> DependencyRefresh:
        raise RuntimeError("The search broke.")

    monkeypatch.setattr(server_app, "refresh_web_dependencies", refresh)

    with TestClient(env.application, client=PROXY) as client:
        _join_refresh_thread()
        assert client.get(
            "/dependencies/banner", headers=ADMIN
        ).status_code == (200)


def test_662_a_synchronization_looks_for_new_editions_before_it_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _setup(tmp_path)
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    env.git("remote", "add", "origin", str(origin))
    env.git("push", "-q", "-u", "origin", "main")
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", str(origin), str(other))
    (other / "input" / "software.sdoc").write_text(
        SOFTWARE.replace("Local.", "Local text."), encoding="utf8"
    )
    _git(other, "commit", "-q", "-a", "-m", "colleague")
    _git(other, "push", "-q")
    calls: List[Any] = []

    def refresh(*arguments: Any) -> DependencyRefresh:
        calls.append(arguments)
        return _create_refresh(has_changed=False, offline=True)

    monkeypatch.setattr(git_sync_router, "refresh_web_dependencies", refresh)

    response = env.client.post("/actions/git/sync", headers=ADMIN)

    assert response.status_code == 200, response.text
    assert calls == [
        (
            str(env.input_path),
            os.path.abspath(env.config.output_dir),
            env.config.git,
        )
    ]
    assert "does not answer: no new edition of SYS was looked for" in (
        response.text
    )
    # Nothing came, and the search goes on: a server that is never restarted
    # would not see a new edition otherwise.
    calls.clear()
    assert (
        env.client.post("/actions/git/sync", headers=ADMIN).status_code == 200
    )
    assert len(calls) == 1


@pytest.mark.parametrize("has_changed", [False, True])
def test_662_b_a_synchronization_that_brought_nothing_reads_again_on_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, has_changed: bool
) -> None:
    env = _setup(tmp_path)
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    env.git("remote", "add", "origin", str(origin))
    env.git("push", "-q", "-u", "origin", "main")
    calls: List[Any] = []
    builds: List[bool] = []
    build_index = ExportAction.build_index

    def refresh(*arguments: Any) -> DependencyRefresh:
        calls.append(arguments)
        return _create_refresh(has_changed=has_changed)

    def count_build(self: ExportAction) -> Any:
        builds.append(True)
        return build_index(self)

    monkeypatch.setattr(git_sync_router, "refresh_web_dependencies", refresh)
    monkeypatch.setattr(ExportAction, "build_index", count_build)

    response = env.client.post("/actions/git/sync", headers=ADMIN)

    assert response.status_code == 200, response.text
    assert len(calls) == 1
    # A search that changed nothing does not read the project again.
    assert builds == ([True] if has_changed else [])


def test_662_c_a_failed_synchronization_looks_for_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _setup(tmp_path)
    calls: List[Any] = []

    def refresh(*arguments: Any) -> DependencyRefresh:
        calls.append(arguments)
        return _create_refresh(has_changed=True)

    monkeypatch.setattr(git_sync_router, "refresh_web_dependencies", refresh)

    # The project has no remote: the synchronization does not take place.
    response = env.client.post("/actions/git/sync", headers=ADMIN)

    assert response.status_code == 200, response.text
    assert calls == []


def test_662_d_the_end_of_a_resolved_merge_looks_for_new_editions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _setup(tmp_path)
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    env.git("remote", "add", "origin", str(origin))
    env.git("push", "-q", "-u", "origin", "main")
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", str(origin), str(other))
    software = Path("input") / "software.sdoc"
    (other / software).write_text(
        SOFTWARE.replace("Local.", "Server."), encoding="utf8"
    )
    _git(other, "commit", "-q", "-a", "-m", "colleague")
    _git(other, "push", "-q")
    (env.root / software).write_text(
        SOFTWARE.replace("Local.", "Mine."), encoding="utf8"
    )
    env.git("commit", "-q", "-a", "-m", "mine")
    calls: List[Any] = []

    def refresh(*arguments: Any) -> DependencyRefresh:
        calls.append(arguments)
        return _create_refresh(has_changed=False, offline=True)

    monkeypatch.setattr(git_sync_router, "refresh_web_dependencies", refresh)
    env.client.post("/actions/git/sync", headers=ADMIN)
    # The merge waits: nothing is looked for yet.
    assert calls == []
    view = env.client.get(
        "/actions/git/sync_conflicts?file=input/software.sdoc", headers=ADMIN
    ).text
    data = json.loads(view.split('id="gs-data">')[1].split("</script>")[0])
    [region] = data.keys()

    done = env.client.post(
        "/actions/git/sync/resolve",
        data={
            "file": "input/software.sdoc",
            "texts": json.dumps({region: data[region]["server"]}),
        },
        headers=ADMIN,
    )

    assert done.status_code == 200, done.text
    assert len(calls) == 1
    assert "does not answer" in unquote(done.json()["next"])


def test_661_c_the_desktop_application_does_not_run_the_search_of_the_web(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _setup(tmp_path, desktop=True, desktop_role="administrator")
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    env.git("remote", "add", "origin", str(origin))
    env.git("push", "-q", "-u", "origin", "main")
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", str(origin), str(other))
    (other / "input" / "software.sdoc").write_text(
        SOFTWARE.replace("Local.", "Server."), encoding="utf8"
    )
    _git(other, "commit", "-q", "-a", "-m", "colleague")
    _git(other, "push", "-q")
    calls: List[Any] = []

    def refresh(*arguments: Any) -> DependencyRefresh:
        calls.append(arguments)
        return _create_refresh(has_changed=True)

    monkeypatch.setattr(server_app, "refresh_web_dependencies", refresh)
    monkeypatch.setattr(git_sync_router, "refresh_web_dependencies", refresh)

    # The start of the application and a synchronization that brings a change:
    # the desktop application does its own search in its own update.
    with TestClient(env.application) as client:
        _join_refresh_thread()
        response = client.post("/actions/git/sync")

    assert response.status_code == 200, response.text
    assert env.git("log", "-1", "--format=%s") == "colleague"
    assert calls == []


def test_663_the_pages_of_the_web_ask_for_the_banner(env: _Env) -> None:
    page = env.client.get("/input/software.html", headers=ADMIN).text

    assert page.count('fetch("/dependencies/banner"') == 1


def test_664_the_desktop_commit_is_sent_and_the_texts_have_no_tool_word(
    tmp_path: Path,
) -> None:
    env = _setup(tmp_path, desktop=True)
    sent: List[bool] = []
    assert env.context.git_committer is not None
    env.context.git_committer.after_commit = lambda: sent.append(True)
    banner = env.client.get("/dependencies/banner")
    texts = [banner.text]

    response = env.switch({})

    assert response.status_code == 303
    assert sent == [True]
    assert env.git("log", "-1", "--format=%s") == (
        "feat(doc): follow SYS-SPEC/C for SYS"
    )
    refused = env.switch({}, edition="D")
    texts.append(refused.text)
    for text_ in texts:
        assert BANNED_WORDS.findall(_visible(text_)) == []


def test_665_the_routes_have_their_role() -> None:
    assert ROUTE_ROLES[("GET", "/dependencies/banner")] == "reader"
    assert (
        ROUTE_ROLES[("POST", "/actions/dependencies/next_edition")]
        == "publisher"
    )


def _create_refresh(
    *, has_changed: bool, offline: bool = False
) -> DependencyRefresh:
    load = DependencyLoad(
        path="",
        exists=True,
        dependencies=DependencyFile((SYSTEM,)),
        errors=(),
    )
    failures = (
        (EditionCheckFailure(SYSTEM, CheckFailure.UNREACHABLE),)
        if offline
        else ()
    )
    return DependencyRefresh(
        load,
        EditionCheck((), failures, offline),
        DependencyFetch(load, (), False),
        has_changed,
    )


def _join_refresh_thread() -> None:
    for thread_ in threading.enumerate():
        if thread_.name == "dependencies-refresh":
            thread_.join(30)


def _visible(html_text: str) -> str:
    text = re.sub(r"<style.*?</style>", " ", html_text, flags=re.DOTALL)
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.DOTALL)
    return re.sub(r"<[^>]+>", " ", text)
