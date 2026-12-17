"""
The synchronization of a project of the desktop application looks at the
dependencies of the project as its last step: it fetches the editions that
the project follows and looks for the new ones. The search itself is tested in
tests/unit/strictdoc/features/dependencies; here the search is replaced by a
function that tells what it was given.
"""

from pathlib import Path
from typing import Any, List, Optional, Tuple

import pytest
from git import Repo

from strictdoc.features.dependencies.dependency_file import (
    DependencyFile,
    DependencyLoad,
)
from strictdoc.features.dependencies.edition_fetch import DependencyFetch
from strictdoc.features.dependencies.edition_updates import DependencyRefresh
from strictdoc.features.desktop import project_sync
from strictdoc.features.desktop.git_access import GitAccess
from strictdoc.features.desktop.project_sync import SyncOutcome
from strictdoc.features.desktop.settings import (
    DesktopSettings,
    save_settings,
)
from strictdoc.features.desktop.workspace import WorkspaceError
from tests.unit.strictdoc.features.desktop.test_sync import (
    AUTHOR,
    AUTHOR_ACTOR,
    Project,
)


@pytest.fixture(name="project")
def fixture_project(tmp_path: Path) -> Project:
    return Project(tmp_path)


class _Search:
    """The search for the dependencies, replaced: it tells how it was called."""

    def __init__(self, project: Project, has_changed: bool = False) -> None:
        self.project: Project = project
        self.has_changed: bool = has_changed
        self.calls: List[Tuple[str, GitAccess, DesktopSettings]] = []
        self.is_gate_free: List[bool] = []
        self.error: Optional[Exception] = None

    def __call__(
        self, project_root: str, git_access: GitAccess, settings: Any
    ) -> DependencyRefresh:
        self.calls.append((project_root, git_access, settings))
        # The gate is not held while the network is used.
        is_free = self.project.gate.try_acquire()
        self.is_gate_free.append(is_free)
        if is_free:
            self.project.gate.release()
        if self.error is not None:
            raise self.error
        load = DependencyLoad(
            path="",
            exists=True,
            dependencies=DependencyFile(()),
            errors=(),
        )
        return DependencyRefresh(
            load, None, DependencyFetch(load, (), False), self.has_changed
        )


class _Updates:
    """The notice to the server of the project, replaced."""

    def __init__(self, project: Project) -> None:
        self.project: Project = project
        self.calls: List[Any] = []
        self.is_gate_held: List[bool] = []

    def __call__(self, changed_paths: List[str], **keywords: Any) -> None:
        del keywords
        self.calls.append(changed_paths)
        is_free = self.project.gate.try_acquire()
        self.is_gate_held.append(not is_free)
        if is_free:
            self.project.gate.release()


def _install(
    project: Project, monkeypatch: pytest.MonkeyPatch, has_changed: bool
) -> Tuple[_Search, _Updates]:
    search = _Search(project, has_changed)
    updates = _Updates(project)
    monkeypatch.setattr(project_sync, "refresh_desktop_dependencies", search)
    project.runtime.apply_update = updates  # type: ignore[method-assign]
    return search, updates


def test_671_a_synchronization_looks_at_the_dependencies_and_tells_the_server(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    search, updates = _install(project, monkeypatch, has_changed=True)
    git_access = GitAccess()
    settings_path = project.root / "settings.json"
    save_settings(
        DesktopSettings(gitlab_url="http://127.0.0.1:1"), settings_path
    )

    project_sync.synchronize_project(
        str(project.folder),
        git_access=git_access,
        gate=project.gate,
        runtime=project.runtime,
        author_provider=lambda: AUTHOR,
        role=None,
        send_queue=project.queue,
        settings_path=settings_path,
    )

    assert len(search.calls) == 1
    folder, access, settings = search.calls[0]
    assert folder == str(project.folder)
    assert access is git_access
    assert settings.gitlab_url == "http://127.0.0.1:1"
    assert updates.calls == [[]]
    assert updates.is_gate_held == [True]


def test_672_nothing_changed_gives_no_notice_to_the_server(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    search, updates = _install(project, monkeypatch, has_changed=False)

    assert project.synchronize() is False

    assert len(search.calls) == 1
    assert updates.calls == []


def test_673_offline_the_update_fails_before_the_dependencies(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    search, updates = _install(project, monkeypatch, has_changed=True)
    before = project.read()
    Repo(project.folder).git.remote("set-url", "origin", "/nowhere/at/all")

    with pytest.raises(WorkspaceError):
        project.synchronize()

    assert search.calls == []
    assert updates.calls == []
    assert project.read() == before


def test_674_a_merge_that_waits_stops_before_the_dependencies(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    search, _ = _install(project, monkeypatch, has_changed=True)
    project.change_statement("shall brake", "shall brake hard", AUTHOR_ACTOR)
    project.colleague_changes("shall brake", "shall brake softly")

    assert project.synchronize() is True

    assert search.calls == []
    # The next update stops at the merge too.
    assert project.synchronize() is False
    assert search.calls == []


def test_675_a_failure_of_the_search_changes_nothing_else(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    search, updates = _install(project, monkeypatch, has_changed=True)
    search.error = RuntimeError("The search broke.")
    project.colleague_sends({"other.sdoc": "[DOCUMENT]\nTITLE: Other\n"})

    outcome_is_updated = project.synchronize()

    assert outcome_is_updated is True
    assert len(search.calls) == 1
    # Only the notice of the update itself, for the file of the colleague.
    assert updates.calls == [[str(project.folder / "other.sdoc")]]
    assert "TITLE: Other" in project.read("other.sdoc")


def test_676_the_search_runs_without_the_gate_of_the_project(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    search, _ = _install(project, monkeypatch, has_changed=True)

    project.synchronize()

    assert search.is_gate_free == [True]


def test_677_the_outcome_is_the_one_of_the_update(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install(project, monkeypatch, has_changed=True)

    outcome = project_sync.synchronize_project(
        str(project.folder),
        git_access=GitAccess(),
        gate=project.gate,
        runtime=project.runtime,
        author_provider=lambda: AUTHOR,
        role=None,
        send_queue=project.queue,
    )

    assert outcome is SyncOutcome.UP_TO_DATE
