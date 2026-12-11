"""
The submodules of a project of the desktop application: the clone and the
synchronization bring them, recursively. A submodule that is on another server
than the project is left out before anything is taken from the network, and a
submodule that cannot be brought is left out too. Neither one cancels a clone
or replaces the result of an update: it comes as a warning next to it. The
network of the submodules never holds the gate of the project.
"""

import shutil
import socket
import threading
import time
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Tuple

import pytest
from git import Git, Repo
from starlette.applications import Starlette
from starlette.testclient import TestClient

from strictdoc.features.desktop import project_gate, workspace
from strictdoc.features.desktop.git_access import DesktopGitService, GitAccess
from strictdoc.features.desktop.local_server import (
    create_desktop_project_config,
    create_project_application,
)
from strictdoc.features.desktop.project_gate import ProjectGate
from strictdoc.features.desktop.project_runtime import (
    ProjectRuntime,
    get_project_runtime,
)
from strictdoc.features.desktop.project_status import ProjectStatus, SendState
from strictdoc.features.desktop.project_sync import (
    SyncOutcome,
    synchronize_project,
)
from strictdoc.features.git_config.git_service import Author, GitServiceError
from strictdoc.features.i18n import i18n
from strictdoc.features.roles.principal import Principal

AUTHOR = Author("Jeanne Dupont", "jeanne@example.org")
COMMIT_ENVIRONMENT = {
    "GIT_AUTHOR_NAME": "Seed",
    "GIT_AUTHOR_EMAIL": "seed@example.org",
    "GIT_COMMITTER_NAME": "Seed",
    "GIT_COMMITTER_EMAIL": "seed@example.org",
}
DOCUMENT = (
    "[DOCUMENT]\nTITLE: Doc\n\n"
    "[REQUIREMENT]\nUID: REQ-1\nSTATEMENT: The system shall brake.\n"
)
OTHER_SERVER_URL = "https://other.example.org/group/sub.git"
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
def fixture_restore_language() -> Iterator[None]:
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


class FakeQueue:
    def get_status(self, folder: str) -> ProjectStatus:
        del folder
        return ProjectStatus(SendState.IDLE)

    def notify(self, folder: str) -> None:
        del folder


def test_001_a_clone_brings_the_submodules(tmp_path: Path) -> None:
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    folder.mkdir()

    workspace.clone_project(f"file://{bare}", str(folder))

    assert (folder / "libs" / "sub" / "sub.sdoc").is_file()
    lines = _get_submodule_status(folder)
    assert len(lines) > 0
    assert all(line_.startswith(" ") for line_ in lines)


def test_002_a_clone_brings_the_submodules_of_a_submodule(
    tmp_path: Path,
) -> None:
    _create_bare(tmp_path, "leaf", {"leaf.sdoc": DOCUMENT})
    _create_bare(
        tmp_path,
        "sub",
        {"sub.sdoc": DOCUMENT},
        {"libs/leaf": "../leaf.git"},
    )
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    folder.mkdir()

    workspace.clone_project(f"file://{bare}", str(folder))

    assert (folder / "libs" / "sub" / "libs" / "leaf" / "leaf.sdoc").is_file()


def test_003_a_part_on_another_server_is_left_out_of_the_clone(
    tmp_path: Path,
) -> None:
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": OTHER_SERVER_URL},
    )
    folder = tmp_path / "project"
    folder.mkdir()

    warnings = workspace.clone_project(f"file://{bare}", str(folder))

    assert (folder / "doc.sdoc").is_file()
    assert not any((folder / "libs" / "sub").iterdir())
    assert len(warnings) == 1
    assert "libs/sub" in warnings[0]
    assert "https://other.example.org" in warnings[0]
    assert "file://" in warnings[0]
    for word_ in FORBIDDEN_WORDS:
        assert word_ not in warnings[0].lower().split(), word_


def test_004_a_refused_part_keeps_the_other_parts(tmp_path: Path) -> None:
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git", "libs/other": OTHER_SERVER_URL},
    )
    folder = tmp_path / "absent"

    warnings = workspace.clone_project(f"file://{bare}", str(folder))

    assert (folder / "libs" / "sub" / "sub.sdoc").is_file()
    assert len(warnings) == 1
    assert "libs/other" in warnings[0]


def test_005_a_relative_address_that_leaves_the_server_is_refused(
    tmp_path: Path,
) -> None:
    _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../../../evil.org/x.git"},
    )
    work = tmp_path / "super-work"
    repo = Repo(work)
    repo.git.remote(
        "add", "origin", "https://gitlab.example.org/group/proj.git"
    )
    repo.close()

    report = workspace.update_submodules(str(work))

    assert "https://evil.org" in report.warnings[0]
    assert "https://gitlab.example.org" in report.warnings[0]
    assert not (work / "libs" / "sub" / ".git").exists()


def test_006_the_refusal_is_in_french_in_french(tmp_path: Path) -> None:
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": OTHER_SERVER_URL},
    )
    folder = tmp_path / "project"
    folder.mkdir()
    i18n.set_language("fr")

    warnings = workspace.clone_project(f"file://{bare}", str(folder))

    assert warnings[0].startswith("Une partie du projet")


def test_007_the_synchronization_brings_a_new_submodule(
    tmp_path: Path,
) -> None:
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(tmp_path, "super", {"doc.sdoc": DOCUMENT})
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()
    _colleague_commits(
        tmp_path,
        bare,
        lambda repo_, path_: _add_submodules(
            repo_, path_, tmp_path, {"libs/sub": "../sub.git"}
        ),
    )
    runtime, rebuilt = _create_runtime()

    outcome = _synchronize(folder, runtime, ProjectGate())

    assert outcome is SyncOutcome.UPDATED
    assert (folder / "libs" / "sub" / "sub.sdoc").is_file()
    assert len(rebuilt) > 0


def test_008_the_synchronization_follows_a_new_commit_of_a_submodule(
    tmp_path: Path,
) -> None:
    sub_bare = _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    folder.mkdir()
    workspace.clone_project(f"file://{bare}", str(folder))
    _colleague_commits(
        tmp_path,
        sub_bare,
        lambda repo_, path_: _write_files(
            repo_, path_, {"sub2.sdoc": DOCUMENT}
        ),
    )
    new_sha = _get_head(sub_bare)

    def advance_link(repo: Repo, path: Path) -> None:
        del path
        repo.git.update_index("--cacheinfo", f"160000,{new_sha},libs/sub")

    _colleague_commits(tmp_path, bare, advance_link)
    runtime, rebuilt = _create_runtime()

    outcome = _synchronize(folder, runtime, ProjectGate())

    assert outcome is SyncOutcome.UPDATED
    assert (folder / "libs" / "sub" / "sub2.sdoc").is_file()
    assert len(rebuilt) > 0


def test_009_the_synchronization_completes_an_older_clone(
    tmp_path: Path,
) -> None:
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()
    assert not (folder / "libs" / "sub" / "sub.sdoc").exists()
    runtime, rebuilt = _create_runtime()

    outcome = _synchronize(folder, runtime, ProjectGate())

    assert outcome is SyncOutcome.UPDATED
    assert (folder / "libs" / "sub" / "sub.sdoc").is_file()
    assert len(rebuilt) > 0


def test_010_a_project_without_submodules_runs_no_submodule_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bare = _create_bare(tmp_path, "super", {"doc.sdoc": DOCUMENT})
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()
    runtime, rebuilt = _create_runtime()

    def fail(*arguments: object, **options: object) -> None:
        del arguments, options
        raise AssertionError("A Git command ran for the submodules.")

    with monkeypatch.context() as context_:
        context_.setattr(workspace, "Repo", fail)
        assert (
            workspace.update_submodules(str(folder))
            == workspace.SubmoduleReport()
        )
    monkeypatch.setattr(workspace, "_needs_submodule_update", fail)
    monkeypatch.setattr(workspace, "_update_submodule_tree", fail)
    outcome = _synchronize(folder, runtime, ProjectGate())

    assert outcome is SyncOutcome.UP_TO_DATE
    assert rebuilt == []


def test_011_the_submodules_wait_while_the_user_types(tmp_path: Path) -> None:
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()
    runtime, _ = _create_runtime()
    gate = ProjectGate()
    runtime.leases.renew("page-1")

    with pytest.raises(workspace.UpdateDeferredError):
        _synchronize(folder, runtime, gate)

    assert not (folder / "libs" / "sub" / "sub.sdoc").exists()
    runtime.leases.release("page-1")
    runtime.leases.close()
    assert _synchronize(folder, runtime, gate) is SyncOutcome.UPDATED
    assert (folder / "libs" / "sub" / "sub.sdoc").is_file()


def test_012_the_update_on_request_is_up_to_date_and_names_the_refused_part(
    tmp_path: Path,
) -> None:
    bare = _create_bare(tmp_path, "super", {"doc.sdoc": DOCUMENT})
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()
    client = TestClient(_create_application(folder))
    runtime = get_project_runtime(str(folder))
    _colleague_commits(
        tmp_path,
        bare,
        lambda repo_, path_: _add_submodules(
            repo_, path_, tmp_path, {"libs/sub": OTHER_SERVER_URL}
        ),
    )
    client.post("/actions/git/sync")

    answer = client.post("/actions/git/sync")

    assert answer.status_code == 200
    assert answer.json()["state"] == "up_to_date"
    assert answer.json()["message"] == "The project is up to date."
    warning = answer.json()["warning"]
    assert "libs/sub" in warning
    assert "https://other.example.org" in warning
    for word_ in FORBIDDEN_WORDS:
        assert word_ not in warning.lower().split(), word_
    runtime.leases.close()


def test_013_a_refusal_at_a_lower_level_keeps_the_update(
    tmp_path: Path,
) -> None:
    sub_bare = _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    folder.mkdir()
    workspace.clone_project(f"file://{bare}", str(folder))
    new_text = DOCUMENT + "\n[REQUIREMENT]\nUID: REQ-2\nSTATEMENT: New.\n"

    def change_sub(repo: Repo, path: Path) -> None:
        _write_files(repo, path, {"sub.sdoc": new_text})
        _add_submodules(repo, path, tmp_path, {"libs/leaf": OTHER_SERVER_URL})

    _colleague_commits(tmp_path, sub_bare, change_sub)
    new_sha = _get_head(sub_bare)

    def advance_link(repo: Repo, path: Path) -> None:
        del path
        repo.git.update_index("--cacheinfo", f"160000,{new_sha},libs/sub")

    _colleague_commits(tmp_path, bare, advance_link)
    runtime = ProjectRuntime()
    seen: List[str] = []
    runtime.rebuild_and_notify = lambda: seen.append(
        (folder / "libs" / "sub" / "sub.sdoc").read_text(encoding="utf-8")
    )
    warnings: List[str] = []

    outcome = _synchronize(folder, runtime, ProjectGate(), warnings=warnings)

    assert outcome is SyncOutcome.UPDATED
    sub_text = (folder / "libs" / "sub" / "sub.sdoc").read_text(
        encoding="utf-8"
    )
    assert sub_text == new_text
    assert seen[-1] == new_text
    assert len(warnings) == 1
    assert "libs/sub/libs/leaf" in warnings[0]


def test_014_a_commit_that_exists_only_here_is_left_as_it_is(
    tmp_path: Path,
) -> None:
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    folder.mkdir()
    workspace.clone_project(f"file://{bare}", str(folder))
    sub_folder = folder / "libs" / "sub"
    local_sha = _commit_local_work(sub_folder)
    runtime, _ = _create_runtime()
    warnings: List[str] = []

    outcome = _synchronize(folder, runtime, ProjectGate(), warnings=warnings)

    assert outcome is SyncOutcome.UP_TO_DATE
    assert len(warnings) == 1
    assert "libs/sub" in warnings[0]
    assert (sub_folder / "mine.sdoc").is_file()
    assert _get_head(sub_folder) == local_sha


def test_015_the_warning_for_local_work_is_clear_and_in_french(
    tmp_path: Path,
) -> None:
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    folder.mkdir()
    workspace.clone_project(f"file://{bare}", str(folder))
    _commit_local_work(folder / "libs" / "sub")
    runtime, _ = _create_runtime()
    warnings: List[str] = []
    i18n.set_language("fr")

    _synchronize(folder, runtime, ProjectGate(), warnings=warnings)

    assert warnings[0].startswith("La partie du projet, libs/sub")
    for word_ in FORBIDDEN_WORDS:
        assert word_ not in warnings[0].lower().split(), word_


def test_016_a_commit_that_only_a_tag_names_is_not_local_work(
    tmp_path: Path,
) -> None:
    sub_bare = _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    # A commit that the server has, and that only the tag "v1" names.
    sub_work = Repo(tmp_path / "sub-work")
    sub_work.git.checkout("-b", "old")
    _write_files(sub_work, tmp_path / "sub-work", {"old.sdoc": DOCUMENT})
    _commit(sub_work, "Old")
    tagged_sha = sub_work.head.commit.hexsha
    sub_work.git.tag("v1")
    sub_work.git.push(str(sub_bare), "v1")
    sub_work.close()
    bare = _create_bare(tmp_path, "super", {"doc.sdoc": DOCUMENT})

    def link_tagged(repo: Repo, path: Path) -> None:
        _add_submodules(repo, path, tmp_path, {"libs/sub": "../sub.git"})
        repo.git.update_index("--cacheinfo", f"160000,{tagged_sha},libs/sub")

    _colleague_commits(tmp_path, bare, link_tagged)
    folder = tmp_path / "project"
    folder.mkdir()
    workspace.clone_project(f"file://{bare}", str(folder))
    assert _get_head(folder / "libs" / "sub") == tagged_sha
    main_sha = _get_head(sub_bare)

    def advance_link(repo: Repo, path: Path) -> None:
        del path
        repo.git.update_index("--cacheinfo", f"160000,{main_sha},libs/sub")

    _colleague_commits(tmp_path, bare, advance_link)
    runtime, _ = _create_runtime()

    outcome = _synchronize(folder, runtime, ProjectGate())

    assert outcome is SyncOutcome.UPDATED
    assert _get_head(folder / "libs" / "sub") == main_sha


def test_018_the_update_on_request_says_updated_and_names_the_refused_part(
    tmp_path: Path,
) -> None:
    bare = _create_bare(tmp_path, "super", {"doc.sdoc": DOCUMENT})
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()
    client = TestClient(_create_application(folder))
    runtime = get_project_runtime(str(folder))

    def add_file_and_submodule(repo_: Repo, path_: Path) -> None:
        (path_ / "colleague.sdoc").write_text(
            "[DOCUMENT]\nTITLE: Colleague\n", encoding="utf-8"
        )
        repo_.index.add(["colleague.sdoc"])
        _add_submodules(repo_, path_, tmp_path, {"libs/sub": OTHER_SERVER_URL})

    _colleague_commits(tmp_path, bare, add_file_and_submodule)
    assert not (folder / "colleague.sdoc").exists()

    answer = client.post("/actions/git/sync")

    assert answer.status_code == 200
    assert answer.json()["state"] == "updated"
    assert (folder / "colleague.sdoc").is_file()
    assert "libs/sub" in answer.json()["warning"]
    runtime.leases.close()


def test_019_a_part_that_cannot_be_brought_keeps_the_update(
    tmp_path: Path,
) -> None:
    bare = _create_bare(tmp_path, "super", {"doc.sdoc": DOCUMENT})
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()

    def add_file_and_missing_part(repo_: Repo, path_: Path) -> None:
        (path_ / "colleague.sdoc").write_text(
            "[DOCUMENT]\nTITLE: Colleague\n", encoding="utf-8"
        )
        repo_.index.add(["colleague.sdoc"])
        _add_submodules(
            repo_, path_, tmp_path, {"libs/missing": "../missing.git"}
        )

    _colleague_commits(tmp_path, bare, add_file_and_missing_part)
    runtime, _ = _create_runtime()
    warnings: List[str] = []

    outcome = _synchronize(folder, runtime, ProjectGate(), warnings=warnings)

    assert outcome is SyncOutcome.UPDATED
    assert (folder / "colleague.sdoc").is_file()
    assert len(warnings) == 1
    assert warnings[0].startswith(
        "A part of the project, libs/missing, could not be brought"
    )
    for word_ in FORBIDDEN_WORDS:
        assert word_ not in warnings[0].lower().split(), word_


def test_020_a_part_that_cannot_be_brought_keeps_the_clone(
    tmp_path: Path,
) -> None:
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/missing": "../missing.git"},
    )
    folder = tmp_path / "project"
    folder.mkdir()

    warnings = workspace.clone_project(f"file://{bare}", str(folder))

    assert (folder / "doc.sdoc").is_file()
    assert len(warnings) == 1
    assert "libs/missing" in warnings[0]


def test_021_a_link_without_an_entry_does_not_stop_the_synchronization(
    tmp_path: Path,
) -> None:
    bare = _create_project_with_orphan_link(tmp_path)
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()
    runtime, _ = _create_runtime()
    warnings: List[str] = []

    outcome = _synchronize(folder, runtime, ProjectGate(), warnings=warnings)

    assert outcome is SyncOutcome.UPDATED
    assert (folder / "libs" / "sub" / "sub.sdoc").is_file()
    assert warnings == []
    second_outcome = _synchronize(folder, runtime, ProjectGate())
    assert second_outcome is SyncOutcome.UP_TO_DATE


def test_022_a_link_without_an_entry_does_not_stop_the_clone(
    tmp_path: Path,
) -> None:
    bare = _create_project_with_orphan_link(tmp_path)
    folder = tmp_path / "project"
    folder.mkdir()

    warnings = workspace.clone_project(f"file://{bare}", str(folder))

    assert warnings == []
    assert (folder / "libs" / "sub" / "sub.sdoc").is_file()


def test_023_the_download_of_a_part_holds_no_gate_and_stops_after_the_delay(
    tmp_path: Path,
) -> None:
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()
    # A server that takes the connection and never answers.
    silent_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    silent_socket.bind(("127.0.0.1", 0))
    silent_socket.listen(5)
    gate = ProjectGate()
    gate.acquire()
    try:
        silent_url = f"http://127.0.0.1:{silent_socket.getsockname()[1]}"
        repo = Repo(folder)
        repo.git.remote("set-url", "origin", f"{silent_url}/super.git")
        repo.close()
        access = GitAccess(
            get_gitlab_url=lambda: silent_url,
            get_access_token=lambda: None,
            network_timeout_seconds=600,
        )
        runtime, _ = _create_runtime()
        reports: List[workspace.SubmoduleReport] = []

        def run() -> None:
            reports.append(
                workspace.update_submodules(
                    str(folder),
                    git_access=access,
                    gate=gate,
                    runtime=runtime,
                    timeout_seconds=1,
                )
            )

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        thread.join(timeout=20)

        # The download did not wait for the gate, and the timer stopped it.
        assert not thread.is_alive()
        assert len(reports) == 1
        assert len(reports[0].warnings) == 1
        assert "libs/sub" in reports[0].warnings[0]
        assert not any((folder / "libs" / "sub").iterdir())
    finally:
        gate.release()
        silent_socket.close()


def test_024_the_git_screen_update_keeps_local_work(tmp_path: Path) -> None:
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    folder.mkdir()
    workspace.clone_project(f"file://{bare}", str(folder))
    sub_folder = folder / "libs" / "sub"
    local_sha = _commit_local_work(sub_folder)

    with pytest.raises(GitServiceError) as error_info:
        DesktopGitService(str(folder), GitAccess()).submodule_update(
            str(folder)
        )

    assert "libs/sub" in str(error_info.value)
    assert _get_head(sub_folder) == local_sha


def test_025_the_git_screen_update_rebuilds_the_index(tmp_path: Path) -> None:
    sub_bare = _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    folder.mkdir()
    workspace.clone_project(f"file://{bare}", str(folder))
    _colleague_commits(
        tmp_path,
        sub_bare,
        lambda repo_, path_: _write_files(
            repo_, path_, {"sub2.sdoc": DOCUMENT}
        ),
    )
    new_sha = _get_head(sub_bare)

    def advance_link(repo: Repo, path: Path) -> None:
        del path
        repo.git.update_index("--cacheinfo", f"160000,{new_sha},libs/sub")

    _colleague_commits(tmp_path, bare, advance_link)
    # Only the link moves: no synchronization of the project is run.
    project_repo = Repo(folder)
    project_repo.git.pull("--ff-only")
    project_repo.close()
    runtime = get_project_runtime(str(folder))
    notes: List[str] = []
    runtime.rebuild_and_notify = lambda: notes.append("rebuilt")

    DesktopGitService(str(folder), GitAccess()).submodule_update(str(folder))

    assert (folder / "libs" / "sub" / "sub2.sdoc").is_file()
    assert len(notes) > 0
    runtime.leases.close()


def test_026_the_git_screen_update_takes_the_gate_for_the_files_only() -> None:
    assert (
        "POST",
        "/actions/git/submodule_update",
    ) in project_gate.UNGATED_ROUTES


@pytest.mark.parametrize(
    "address", ["git@127.0.0.1:sub.git", "../sub.git"], ids=["ssh", "relative"]
)
def test_027_an_absolute_name_of_a_part_leaves_the_other_repository_alone(
    tmp_path: Path, address: str
) -> None:
    victim_bare = _create_bare(tmp_path, "victim", {"doc.sdoc": DOCUMENT})
    victim = tmp_path / "victim"
    Repo.clone_from(str(victim_bare), str(victim)).close()
    victim_origin = _get_origin(victim)
    victim_ref = _get_remote_ref(victim)
    # The victim has news that a fetch in it would take.
    _colleague_commits(
        tmp_path,
        victim_bare,
        lambda repo_, path_: _write_files(
            repo_, path_, {"news.sdoc": DOCUMENT}
        ),
    )
    sub_bare = _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(tmp_path, "super", {"doc.sdoc": DOCUMENT})

    def add_absolute_name(repo: Repo, path: Path) -> None:
        text = (
            f'[submodule "{victim}/.git"]\n\tpath = libs/x\n\turl = {address}\n'
        )
        (path / ".gitmodules").write_text(text, encoding="utf-8")
        repo.git.add(".gitmodules")
        repo.git.update_index(
            "--add", "--cacheinfo", f"160000,{_get_head(sub_bare)},libs/x"
        )

    _colleague_commits(tmp_path, bare, add_absolute_name)
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()
    if address.startswith("git@"):
        project_repo = Repo(folder)
        project_repo.git.remote(
            "set-url", "origin", "https://127.0.0.1:1/group/proj.git"
        )
        project_repo.close()

    report = workspace.update_submodules(str(folder))

    assert _get_origin(victim) == victim_origin
    assert _get_remote_ref(victim) == victim_ref
    # The ssh address has no server to reach here. The relative one does, and
    # its part comes like any other, in a folder of Git under "modules".
    if address.startswith("git@"):
        assert len(report.warnings) == 1
        assert "libs/x" in report.warnings[0]
    else:
        assert report.warnings == []
        assert (folder / "libs" / "x" / "sub.sdoc").is_file()


def test_028_a_name_that_leaves_the_folder_of_git_keeps_the_other_parts(
    tmp_path: Path,
) -> None:
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )

    def add_dotdot_name(repo: Repo, path: Path) -> None:
        modules_path = path / ".gitmodules"
        text = modules_path.read_text(encoding="utf-8")
        text += (
            '[submodule "../../escape"]\n\tpath = libs/y\n\turl = ../sub.git\n'
        )
        modules_path.write_text(text, encoding="utf-8")
        repo.git.add(".gitmodules")
        repo.git.update_index(
            "--add", "--cacheinfo", f"160000,{'a' * 40},libs/y"
        )

    _colleague_commits(tmp_path, bare, add_dotdot_name)
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()

    report = workspace.update_submodules(str(folder))

    assert (folder / "libs" / "sub" / "sub.sdoc").is_file()
    assert len(report.warnings) == 1
    assert "libs/y" in report.warnings[0]


def test_029_two_downloads_of_a_part_keep_the_folder_of_the_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub_bare = _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )
    folder = tmp_path / "project"
    Repo.clone_from(str(bare), str(folder)).close()
    part_gitdir = folder / ".git" / "modules" / "libs" / "sub"
    run_network_command = workspace._run_network_command  # noqa: SLF001
    calls: List[str] = []

    def run_after_the_other_call(
        git: object,
        arguments: List[str],
        environment: Dict[str, str],
        timeout_seconds: Optional[float],
    ) -> None:
        # The other call finishes its download while this one starts.
        if "clone" in arguments and len(calls) == 0:
            calls.append("other")
            other_work = tmp_path / "other-work"
            Git().clone(
                "--no-checkout",
                f"--separate-git-dir={part_gitdir}",
                "--",
                str(sub_bare),
                str(other_work),
            )
            shutil.rmtree(other_work)
            (part_gitdir / "from-the-other-call").write_text("1")
        run_network_command(git, arguments, environment, timeout_seconds)

    monkeypatch.setattr(
        workspace, "_run_network_command", run_after_the_other_call
    )

    report = workspace.update_submodules(str(folder))

    assert calls == ["other"]
    assert (part_gitdir / "from-the-other-call").is_file()
    assert report.warnings == []
    assert (folder / "libs" / "sub" / "sub.sdoc").is_file()
    assert [item_.name for item_ in part_gitdir.parent.iterdir()] == ["sub"]


def _create_bare(
    tmp_path: Path,
    name: str,
    files: Dict[str, str],
    submodules: Optional[Dict[str, str]] = None,
) -> Path:
    """
    A bare repository, as the server of a project: its files and its
    submodules (path -> address). The working copy that made it stays in
    "<name>-work".
    """
    work = tmp_path / f"{name}-work"
    work.mkdir()
    repo = Repo.init(work, initial_branch="main")
    _write_files(repo, work, files)
    if submodules is not None:
        _add_submodules(repo, work, tmp_path, submodules)
    _commit(repo, "Seed")
    repo.close()
    bare = tmp_path / f"{name}.git"
    Repo.clone_from(str(work), str(bare), bare=True).close()
    return bare


def _write_files(repo: Repo, folder: Path, files: Dict[str, str]) -> None:
    for name_, content_ in files.items():
        target = folder / name_
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content_, encoding="utf-8")
    repo.git.add(*files)


def _add_submodules(
    repo: Repo, folder: Path, tmp_path: Path, submodules: Dict[str, str]
) -> None:
    """
    Declare the submodules in ".gitmodules" and link each path to the last
    commit of the repository that its address names, when it is a local one.
    The link needs no files, so an address of another server needs no network.
    """
    modules_path = folder / ".gitmodules"
    text = (
        modules_path.read_text(encoding="utf-8")
        if modules_path.exists()
        else ""
    )
    for path_, url_ in submodules.items():
        text += f'[submodule "{path_}"]\n\tpath = {path_}\n\turl = {url_}\n'
    modules_path.write_text(text, encoding="utf-8")
    repo.git.add(".gitmodules")
    for path_, url_ in submodules.items():
        repo.git.update_index(
            "--add",
            "--cacheinfo",
            f"160000,{_get_linked_sha(tmp_path, url_)},{path_}",
        )


def _get_linked_sha(tmp_path: Path, url: str) -> str:
    if url.startswith("../") and (tmp_path / url[len("../") :]).is_dir():
        return _get_head(tmp_path / url[len("../") :])
    return "a" * 40


def _get_origin(folder: Path) -> str:
    repo = Repo(folder)
    try:
        return str(repo.git.config("remote.origin.url"))
    finally:
        repo.close()


def _get_remote_ref(folder: Path) -> str:
    repo = Repo(folder)
    try:
        return str(repo.git.rev_parse("refs/remotes/origin/main"))
    finally:
        repo.close()


def _get_head(bare: Path) -> str:
    repo = Repo(bare)
    try:
        return repo.head.commit.hexsha
    finally:
        repo.close()


def _commit(repo: Repo, message: str) -> None:
    repo.git.commit("-m", message, env=COMMIT_ENVIRONMENT)


def _colleague_commits(
    tmp_path: Path, bare: Path, change: Callable[[Repo, Path], object]
) -> None:
    """A colleague makes the change in a clone of the server and sends it."""
    path = tmp_path / f"colleague-{time.monotonic_ns()}"
    repo = Repo.clone_from(str(bare), str(path))
    change(repo, path)
    _commit(repo, "Change")
    repo.git.push("origin", "main")
    repo.close()


def _create_runtime() -> Tuple[ProjectRuntime, List[str]]:
    runtime = ProjectRuntime()
    rebuilt: List[str] = []
    runtime.rebuild_and_notify = lambda: rebuilt.append("rebuilt")
    return runtime, rebuilt


def _synchronize(
    folder: Path,
    runtime: ProjectRuntime,
    gate: ProjectGate,
    git_access: Optional[GitAccess] = None,
    warnings: Optional[List[str]] = None,
) -> SyncOutcome:
    return synchronize_project(
        str(folder),
        git_access=git_access if git_access is not None else GitAccess(),
        gate=gate,
        runtime=runtime,
        author_provider=lambda: AUTHOR,
        role="author",
        on_submodule_warning=warnings.append if warnings is not None else None,
    )


def _add_orphan_link(repo: Repo, path: str) -> None:
    """A link to a commit at a path that ".gitmodules" does not list."""
    repo.git.update_index("--add", "--cacheinfo", f"160000,{'b' * 40},{path}")


def _create_project_with_orphan_link(tmp_path: Path) -> Path:
    """
    A project with one valid submodule, "libs/sub", and a link "orphan" that
    ".gitmodules" does not list.
    """
    _create_bare(tmp_path, "sub", {"sub.sdoc": DOCUMENT})
    bare = _create_bare(
        tmp_path,
        "super",
        {"doc.sdoc": DOCUMENT},
        {"libs/sub": "../sub.git"},
    )

    def add_link(repo: Repo, path: Path) -> None:
        del path
        _add_orphan_link(repo, "orphan")

    _colleague_commits(tmp_path, bare, add_link)
    return bare


def _commit_local_work(sub_folder: Path) -> str:
    """A commit in a submodule that no server has. It returns its identifier."""
    sub_repo = Repo(sub_folder)
    try:
        (sub_folder / "mine.sdoc").write_text(DOCUMENT, encoding="utf-8")
        sub_repo.git.add("mine.sdoc")
        _commit(sub_repo, "Local")
        return str(sub_repo.head.commit.hexsha)
    finally:
        sub_repo.close()


def _get_submodule_status(folder: Path) -> List[str]:
    repo = Repo(folder)
    try:
        output = str(repo.git.submodule("status", "--recursive"))
    finally:
        repo.close()
    return [line_ for line_ in output.splitlines() if line_ != ""]


def _create_application(folder: Path) -> Starlette:
    config = create_desktop_project_config(
        input_path=str(folder),
        port=None,
        principal_provider=lambda: Principal(user="jdupont", role="author"),
    )
    return create_project_application(
        config,
        lambda: AUTHOR,
        GitAccess(),
        FakeQueue(),  # type: ignore[arg-type]
    )
