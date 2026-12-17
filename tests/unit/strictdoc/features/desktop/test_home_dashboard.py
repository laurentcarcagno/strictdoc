"""
The summary of the projects on the home screen. The tests run the real Git on
repositories of the disk. Nothing reaches the network.
"""

import json
import logging
import os
import shutil
import signal
import socket
import threading
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import FrameType
from typing import Any, Dict, Iterator, List, NoReturn, Optional, Type

import pytest
from git import Actor, Repo

from strictdoc.features.comments.model import Comment, format_comment
from strictdoc.features.dependencies.dependency_file import (
    DEPENDENCIES_FILE_NAME,
    Dependency,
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
from strictdoc.features.desktop import home_dashboard
from strictdoc.features.desktop.git_access import DesktopGitService, GitAccess
from strictdoc.features.desktop.home_dashboard import (
    DashboardProject,
    DashboardReader,
    DashboardRow,
    count_open_comments_in_text,
    read_unsent,
)
from strictdoc.features.desktop.paths import get_project_output_dir
from strictdoc.features.desktop.project_status import ProjectStatus, SendState
from strictdoc.features.git_config.git_service import GitService

ACTOR = Actor("Test", "test@example.org")
SYSTEM = Dependency(
    alias="SYS",
    project="Satellites/SYS",
    document="SYS-SPEC",
    edition="B",
)
COMMIT = "a" * 40


def _create_comment(identifier: str, status: str = "open") -> str:
    comment = Comment(
        body="Check this.",
        id=identifier,
        author="anna",
        date="2026-01-01T00:00:00Z",
        status=status,
    )
    return f"COMMENT: >>>\n{format_comment(comment)}\n<<<\n"


def _create_requirement(uid: str, *comments: str) -> str:
    return (
        f"[REQUIREMENT]\nUID: {uid}\nSTATEMENT: The system shall work.\n"
        + "".join(comments)
        + "\n"
    )


def _create_document(uid: str, *requirements: str) -> str:
    return f"[DOCUMENT]\nTITLE: {uid}\nUID: {uid}\n\n" + "".join(requirements)


def _commit_all(repo: Repo, message: str, date: Optional[int] = None) -> str:
    repo.git.add("-A")
    arguments: Dict[str, Any] = {}
    if date is not None:
        arguments["commit_date"] = f"{date} +0000"
        arguments["author_date"] = f"{date} +0000"
    commit = repo.index.commit(
        message, author=ACTOR, committer=ACTOR, **arguments
    )
    return str(commit.hexsha)


def _create_clone(tmp_path: Path, name: str = "project") -> Path:
    """A clone of a bare repository that has one document."""
    work = tmp_path / f"{name}-work"
    work.mkdir()
    (work / "doc.sdoc").write_text(_create_document("DOC"))
    repo = Repo.init(work, initial_branch="main")
    _commit_all(repo, "Seed")
    repo.close()
    bare = tmp_path / f"{name}-remote.git"
    Repo.clone_from(str(work), str(bare), bare=True).close()
    folder = tmp_path / name
    Repo.clone_from(str(bare), str(folder)).close()
    return folder


def _tag(folder: Path, name: str, date: Optional[int] = None) -> None:
    """A tag on a new commit of the folder."""
    repo = Repo(folder)
    (folder / "notes.txt").write_text(name)
    commit = _commit_all(repo, f"Edition {name}", date)
    repo.create_tag(name, ref=commit)
    repo.close()


def _create_project(
    folder: Path, identifier: str = "demo/alpha", title: str = "Alpha"
) -> DashboardProject:
    return DashboardProject(identifier, title, str(folder), False)


class _Reading:
    def __init__(self, statuses: Optional[Dict[str, ProjectStatus]] = None):
        self.statuses: Dict[str, ProjectStatus] = (
            statuses if statuses is not None else {}
        )
        self.reader: DashboardReader = DashboardReader(
            git_access=GitAccess(), get_send_status=self._get_status
        )

    def read_one(self, project: DashboardProject) -> DashboardRow:
        rows = self.reader.read([project])
        assert len(rows) == 1
        return rows[0]

    def _get_status(self, folder: str) -> ProjectStatus:
        return self.statuses.get(folder, ProjectStatus(SendState.IDLE))


class _TooLong(BaseException):
    """
    The reading did not end in time. It is not an Exception, so that the
    summary does not take it for a failed reading and goes on.
    """


@contextmanager
def _limit_time(seconds: float) -> Iterator[None]:
    """
    Stops a reading that does not end: the search of GitService.repository_root
    for a folder that is gone runs without end.
    """

    def on_alarm(signal_number: int, frame: Optional[FrameType]) -> NoReturn:
        del signal_number, frame
        raise _TooLong("The reading did not end.")

    previous = signal.signal(signal.SIGALRM, on_alarm)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


@pytest.fixture(name="reading")
def fixture_reading() -> _Reading:
    return _Reading()


def _write_dependencies(folder: Path, *dependencies: Dependency) -> None:
    (folder / DEPENDENCIES_FILE_NAME).write_text(
        json.dumps(
            {
                "version": 1,
                "dependencies": [
                    {
                        "alias": dependency_.alias,
                        "project": dependency_.project,
                        "document": dependency_.document,
                        "edition": dependency_.edition,
                    }
                    for dependency_ in dependencies
                ],
            }
        ),
        encoding="utf-8",
    )


def _get_cache_root(folder: Path) -> str:
    return get_dependency_cache_root(str(get_project_output_dir(str(folder))))


def _fetch_edition(folder: Path, dependency: Dependency) -> None:
    """Puts the tree of an edition in the cache, as the fetch leaves it."""
    edition_path = Path(get_edition_path(_get_cache_root(folder), dependency))
    (edition_path / COMMIT).mkdir(parents=True)
    (edition_path / CURRENT_FILE_NAME).write_text(COMMIT, encoding="utf-8")


def test_001_open_comments_of_a_sdoc_text_leave_the_resolved_ones() -> None:
    text = _create_document(
        "DOC",
        _create_requirement(
            "REQ-1", _create_comment("c1"), _create_comment("c2", "resolved")
        ),
        _create_requirement("REQ-2", _create_comment("c3")),
    )

    assert count_open_comments_in_text(text, is_markdown=False) == 2


def test_002_open_comments_of_a_markdown_text() -> None:
    comment = Comment(
        body="Check this.",
        id="c1",
        author="anna",
        date="2026-01-01T00:00:00Z",
        status="open",
    )
    resolved = replace(comment, id="c2", status="resolved")
    text = (
        "# Spec\n\nIntro text.\n\n"
        "## First\n\n"
        f"**Comment**:\n\n{format_comment(comment)}\n\nChecked.\n\n"
        "## Second\n\n"
        f"**Comment**:\n\n{format_comment(resolved)}\n\nChecked.\n"
    )

    assert count_open_comments_in_text(text, is_markdown=True) == 1


def test_003_a_comment_without_header_is_not_counted() -> None:
    # The tree of the project counts such a comment, the home screen does not.
    text = _create_document(
        "DOC",
        "[REQUIREMENT]\nUID: REQ-1\nSTATEMENT: Text.\n"
        "COMMENT: An old comment.\n\n",
    )

    assert count_open_comments_in_text(text, is_markdown=False) == 0


def test_004_a_block_with_a_doubled_identifier_makes_the_count_incomplete(
    tmp_path: Path, reading: _Reading
) -> None:
    text = _create_document(
        "DOC",
        _create_requirement(
            "REQ-1", _create_comment("c1"), _create_comment("c1")
        ),
    )
    (tmp_path / "doc.sdoc").write_text(text)

    assert count_open_comments_in_text(text, is_markdown=False) is None
    row = reading.read_one(_create_project(tmp_path))
    assert row.open_comments is not None
    assert row.open_comments.count == 0
    assert row.open_comments.is_complete is False


def test_005_the_comments_of_a_folder_skip_hidden_folders_and_links(
    tmp_path: Path, reading: _Reading
) -> None:
    text = _create_document(
        "DOC", _create_requirement("REQ-1", _create_comment("c1"))
    )
    (tmp_path / "doc.sdoc").write_text(text)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "more.sdoc").write_text(
        _create_document(
            "MORE", _create_requirement("REQ-2", _create_comment("c2"))
        )
    )
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "skipped.sdoc").write_text(text)
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "skipped.sdoc").write_text(text)
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    (outside / "linked.sdoc").write_text(text)
    (tmp_path / "linked.sdoc").symlink_to(outside / "linked.sdoc")
    (tmp_path / "linked-folder").symlink_to(outside, target_is_directory=True)

    row = reading.read_one(_create_project(tmp_path))

    assert row.open_comments is not None
    assert row.open_comments.count == 2
    assert row.open_comments.is_complete is True


def test_006_a_file_that_did_not_change_is_not_read_again(
    tmp_path: Path, reading: _Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = tmp_path / "first.sdoc"
    first.write_text(
        _create_document(
            "FIRST", _create_requirement("REQ-1", _create_comment("c1"))
        )
    )
    second = tmp_path / "second.sdoc"
    second.write_text(_create_document("SECOND"))
    counted: List[str] = []
    real_count = home_dashboard.count_open_comments_in_text

    def count(text: str, *, is_markdown: bool) -> Optional[int]:
        counted.append(text.splitlines()[1])
        return real_count(text, is_markdown=is_markdown)

    monkeypatch.setattr(home_dashboard, "count_open_comments_in_text", count)
    project = _create_project(tmp_path)

    reading.read_one(project)
    assert len(counted) == 2
    row = reading.read_one(project)
    assert len(counted) == 2
    assert row.open_comments is not None
    assert row.open_comments.count == 1

    # A longer file has another size: only that file is read again.
    second.write_text(
        _create_document(
            "SECOND", _create_requirement("REQ-2", _create_comment("c2"))
        )
    )
    row = reading.read_one(project)
    assert counted[2:] == ["TITLE: SECOND"]
    assert row.open_comments is not None
    assert row.open_comments.count == 2


def test_007_an_unreadable_or_too_large_file_makes_the_count_incomplete(
    tmp_path: Path, reading: _Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "binary.sdoc").write_bytes(b"[DOCUMENT]\nTITLE: \xff\xfe\n")
    project = _create_project(tmp_path)

    row = reading.read_one(project)

    assert row.open_comments is not None
    assert row.open_comments.is_complete is False

    (tmp_path / "binary.sdoc").unlink()
    monkeypatch.setattr(home_dashboard, "MAXIMUM_DOCUMENT_BYTES", 10)
    (tmp_path / "large.sdoc").write_text(_create_document("LARGE"))
    row = reading.read_one(project)
    assert row.open_comments is not None
    assert row.open_comments.count == 0
    assert row.open_comments.is_complete is False


def test_008_too_many_files_make_the_count_incomplete(
    tmp_path: Path, reading: _Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number_ in range(4):
        (tmp_path / f"doc{number_}.sdoc").write_text(
            _create_document(
                f"DOC{number_}",
                _create_requirement("REQ-1", _create_comment("c1")),
            )
        )
    monkeypatch.setattr(home_dashboard, "MAXIMUM_DOCUMENT_FILES", 3)

    row = reading.read_one(_create_project(tmp_path))

    assert row.open_comments is not None
    assert row.open_comments.count == 3
    assert row.open_comments.is_complete is False


def test_009_the_latest_edition_is_the_latest_of_the_documents(
    tmp_path: Path, reading: _Reading
) -> None:
    folder = _create_clone(tmp_path)
    _tag(folder, "DOC-ONE/A1", 1_600_000_000)
    _tag(folder, "DOC-ONE/A", 1_610_000_000)
    _tag(folder, "DOC-TWO/B", 1_620_000_000)
    _tag(folder, "DOC-THREE/A", 1_605_000_000)
    # The latest by date has the smallest name: the name does not decide.
    _tag(folder, "DOC-AAA/A", 1_630_000_000)

    row = reading.read_one(_create_project(folder))

    assert row.is_edition_known is True
    assert row.latest_edition is not None
    assert row.latest_edition.name == "DOC-AAA/A"
    assert row.latest_edition.date == "2021-08-26"
    assert row.latest_edition.is_project_version is False
    assert row.latest_edition.others == (
        "DOC-ONE/A",
        "DOC-THREE/A",
        "DOC-TWO/B",
    )


def test_010_an_old_project_version_is_shown_when_no_document_has_an_edition(
    tmp_path: Path, reading: _Reading
) -> None:
    folder = _create_clone(tmp_path)
    _tag(folder, "A1")
    _tag(folder, "B1")

    row = reading.read_one(_create_project(folder))

    assert row.latest_edition is not None
    assert row.latest_edition.name == "B1"
    assert row.latest_edition.date == ""
    assert row.latest_edition.is_project_version is True


def test_011_no_tag_gives_no_edition(tmp_path: Path, reading: _Reading) -> None:
    folder = _create_clone(tmp_path)

    row = reading.read_one(_create_project(folder))

    assert row.is_edition_known is True
    assert row.latest_edition is None


def test_012_tags_that_did_not_change_are_not_read_again(
    tmp_path: Path, reading: _Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _create_clone(tmp_path)
    _tag(folder, "DOC/A")
    calls: List[str] = []
    real_read = home_dashboard.read_document_editions

    def read(*arguments: Any) -> Any:
        calls.append("read")
        return real_read(*arguments)

    monkeypatch.setattr(home_dashboard, "read_document_editions", read)
    project = _create_project(folder)

    first = reading.read_one(project)
    second = reading.read_one(project)

    assert len(calls) == 1
    assert first.latest_edition == second.latest_edition
    assert second.latest_edition is not None
    assert second.latest_edition.name == "DOC/A"


def test_013_a_new_tag_is_seen(tmp_path: Path, reading: _Reading) -> None:
    folder = _create_clone(tmp_path)
    _tag(folder, "DOC/A1", 1_600_000_000)
    project = _create_project(folder)
    first = reading.read_one(project)
    assert first.latest_edition is not None
    assert first.latest_edition.name == "DOC/A1"

    _tag(folder, "DOC/A", 1_610_000_000)

    second = reading.read_one(project)
    assert second.latest_edition is not None
    assert second.latest_edition.name == "DOC/A"


def test_014_a_choice_that_waits_is_seen(
    tmp_path: Path, reading: _Reading
) -> None:
    folder = _create_clone(tmp_path)
    colleague = tmp_path / "colleague"
    Repo.clone_from(
        str(tmp_path / "project-remote.git"), str(colleague)
    ).close()
    colleague_repo = Repo(colleague)
    (colleague / "colleague.txt").write_text("colleague")
    _commit_all(colleague_repo, "Colleague")
    colleague_repo.git.push("origin", "main")
    colleague_repo.close()
    repo = Repo(folder)
    (folder / "mine.txt").write_text("mine")
    _commit_all(repo, "Mine")
    project = _create_project(folder)
    assert reading.read_one(project).is_choice_waiting is False

    repo.git.update_environment(
        GIT_COMMITTER_NAME=ACTOR.name, GIT_COMMITTER_EMAIL=ACTOR.email
    )
    repo.git.fetch("origin")
    repo.git.merge("--no-commit", "--no-ff", "origin/main")
    repo.close()

    assert reading.read_one(project).is_choice_waiting is True


def test_015_a_folder_that_is_not_a_clone_gives_unknown_values(
    tmp_path: Path, reading: _Reading
) -> None:
    text = _create_document(
        "DOC", _create_requirement("REQ-1", _create_comment("c1"))
    )
    (tmp_path / "doc.sdoc").write_text(text)

    row = reading.read_one(_create_project(tmp_path))

    assert row.is_folder_present is True
    assert row.is_choice_waiting is None
    assert row.is_edition_known is False
    assert row.latest_edition is None
    assert row.open_comments is not None
    assert row.open_comments.count == 1
    assert row.dependencies is not None


def test_016_a_new_major_edition_of_a_dependency_is_read_from_the_cache(
    tmp_path: Path, reading: _Reading
) -> None:
    folder = _create_clone(tmp_path)
    _write_dependencies(folder, SYSTEM)
    candidate = replace(SYSTEM, edition="C")
    write_edition_updates(_get_cache_root(folder), [EditionUpdate(SYSTEM, "C")])
    _fetch_edition(folder, candidate)

    row = reading.read_one(_create_project(folder))

    assert row.dependencies is not None
    assert row.dependencies.errors == ()
    assert [
        (update_.dependency.alias, update_.next_edition)
        for update_ in row.dependencies.updates
    ] == [("SYS", "C")]


def test_017_a_draft_or_an_edition_without_tree_is_not_shown(
    tmp_path: Path, reading: _Reading
) -> None:
    folder = _create_clone(tmp_path)
    _write_dependencies(folder, SYSTEM)
    project = _create_project(folder)
    # An edition that is noted but whose tree is not in the cache.
    write_edition_updates(_get_cache_root(folder), [EditionUpdate(SYSTEM, "C")])
    row = reading.read_one(project)
    assert row.dependencies is not None
    assert row.dependencies.updates == ()

    # A draft of the upstream says nothing, even with a tree.
    draft = replace(SYSTEM, edition="C1")
    write_edition_updates(
        _get_cache_root(folder), [EditionUpdate(SYSTEM, "C1")]
    )
    _fetch_edition(folder, draft)
    row = reading.read_one(project)
    assert row.dependencies is not None
    assert row.dependencies.updates == ()


def test_018_an_invalid_dependency_file_gives_its_errors(
    tmp_path: Path, reading: _Reading
) -> None:
    folder = _create_clone(tmp_path)
    (folder / DEPENDENCIES_FILE_NAME).write_text("not json at all")
    write_edition_updates(_get_cache_root(folder), [EditionUpdate(SYSTEM, "C")])

    row = reading.read_one(_create_project(folder))

    assert row.dependencies is not None
    assert row.dependencies.updates == ()
    assert len(row.dependencies.errors) > 0
    assert DEPENDENCIES_FILE_NAME in row.dependencies.errors[0]


def test_019_a_damaged_cache_file_gives_no_new_edition(
    tmp_path: Path, reading: _Reading
) -> None:
    folder = _create_clone(tmp_path)
    _write_dependencies(folder, SYSTEM)
    _fetch_edition(folder, replace(SYSTEM, edition="C"))
    path = get_edition_updates_path(_get_cache_root(folder))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Path(path).write_text("{abîmé", encoding="utf-8")

    row = reading.read_one(_create_project(folder))

    assert row.dependencies is not None
    assert row.dependencies.updates == ()
    assert row.dependencies.errors == ()


def test_020_the_unsent_count_comes_from_the_queue_status(
    tmp_path: Path,
) -> None:
    folder = _create_clone(tmp_path)
    reading = _Reading(
        {
            str(folder): ProjectStatus(SendState.SIGNED_OUT, count=2),
        }
    )
    project = _create_project(folder)

    row = reading.read_one(project)

    assert row.unsent_count == 2
    assert row.unsent_text == "Sign in to share your changes."
    assert read_unsent(ProjectStatus(SendState.IDLE, count=3)) == (0, "")
    reading.statuses[str(folder)] = ProjectStatus(SendState.IDLE, count=3)
    assert reading.read_one(project).unsent_count == 0


def test_021_a_missing_folder_gives_a_row_without_values(
    tmp_path: Path, reading: _Reading
) -> None:
    row = reading.read_one(_create_project(tmp_path / "gone"))

    assert row.is_folder_present is False
    assert row.unsent_count == 0
    assert row.is_choice_waiting is None
    assert row.latest_edition is None
    assert row.dependencies is None
    assert row.open_comments is None


def test_022_a_reading_that_fails_leaves_the_other_values(
    tmp_path: Path,
    reading: _Reading,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    folder = _create_clone(tmp_path)
    (folder / "doc.sdoc").write_text(
        _create_document(
            "DOC", _create_requirement("REQ-1", _create_comment("c1"))
        )
    )

    def fail(*arguments: Any) -> NoReturn:
        del arguments
        raise RuntimeError("secret detail")

    monkeypatch.setattr(home_dashboard, "read_choice", fail)

    with caplog.at_level(logging.WARNING, logger=home_dashboard.__name__):
        row = reading.read_one(_create_project(folder))

    # The journal tells the project and the type of the error, not its text.
    messages = [record_.getMessage() for record_ in caplog.records]
    assert len(messages) == 1
    assert "demo/alpha" in messages[0]
    assert "RuntimeError" in messages[0]
    assert "secret detail" not in messages[0]
    assert row.is_choice_waiting is None
    assert row.is_edition_known is True
    assert row.dependencies is not None
    assert row.open_comments is not None
    assert row.open_comments.count == 1


def test_023_the_reading_never_touches_the_network(
    tmp_path: Path, reading: _Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _create_clone(tmp_path)
    _tag(folder, "DOC/A")
    _write_dependencies(folder, SYSTEM)

    def refuse(*arguments: Any, **keywords: Any) -> NoReturn:
        del arguments, keywords
        raise AssertionError("The network was touched.")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(DesktopGitService, "fetch", refuse)
    monkeypatch.setattr(DesktopGitService, "fetch_tags", refuse)
    monkeypatch.setattr(DesktopGitService, "push", refuse)

    row = reading.read_one(_create_project(folder))

    assert row.is_choice_waiting is False
    assert row.latest_edition is not None
    assert row.dependencies is not None
    assert row.open_comments is not None


def test_024_the_rows_are_sorted_and_the_caches_forget_the_old_folders(
    tmp_path: Path, reading: _Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    for folder_ in (first, second):
        folder_.mkdir()
        (folder_ / "doc.sdoc").write_text(_create_document("DOC"))
    counted: List[str] = []
    real_count = home_dashboard.count_open_comments_in_text

    def count(text: str, *, is_markdown: bool) -> Optional[int]:
        counted.append(text)
        return real_count(text, is_markdown=is_markdown)

    monkeypatch.setattr(home_dashboard, "count_open_comments_in_text", count)
    projects = [
        DashboardProject("b/second", "beta", str(second), False),
        DashboardProject("a/first", "Alpha", str(first), True),
        DashboardProject("c/third", "alpha", str(tmp_path / "gone"), False),
    ]

    rows = reading.reader.read(projects)

    assert [row_.project.identifier for row_ in rows] == [
        "a/first",
        "c/third",
        "b/second",
    ]
    assert len(counted) == 2
    # A folder that is not asked for is forgotten: it is read again later.
    reading.reader.read([projects[1]])
    assert len(counted) == 2
    reading.reader.read([projects[0]])
    assert len(counted) == 3
    reading.reader.read(projects)
    assert len(counted) == 4


def test_025_editions_of_the_same_day_are_told_apart_by_name(
    tmp_path: Path, reading: _Reading
) -> None:
    folder = _create_clone(tmp_path)
    _tag(folder, "DOC-TWO/A", 1_620_000_000)
    _tag(folder, "DOC-ONE/A", 1_620_000_100)

    row = reading.read_one(_create_project(folder))

    assert row.latest_edition is not None
    assert row.latest_edition.name == "DOC-TWO/A"
    assert row.latest_edition.others == ("DOC-ONE/A",)


@pytest.mark.skipif(
    not hasattr(signal, "SIGALRM"), reason="The time limit needs SIGALRM."
)
@pytest.mark.parametrize(
    ("owner", "name"),
    [
        (DesktopGitService, "is_operation_in_progress"),
        (GitService, "open_repository"),
    ],
)
def test_026_a_folder_that_vanishes_before_a_read_of_git_gives_unknown(
    tmp_path: Path,
    reading: _Reading,
    monkeypatch: pytest.MonkeyPatch,
    owner: Type[GitService],
    name: str,
) -> None:
    folder = _create_clone(tmp_path)
    real_read = getattr(owner, name)

    def read_after_removal(self: Any, path: str, *arguments: Any) -> Any:
        shutil.rmtree(folder, ignore_errors=True)
        return real_read(self, path, *arguments)

    monkeypatch.setattr(owner, name, read_after_removal)

    with _limit_time(20):
        row = reading.read_one(_create_project(folder))

    assert row.is_folder_present is True
    if name == "is_operation_in_progress":
        assert row.is_choice_waiting is None
    else:
        assert row.is_edition_known is False
        assert row.latest_edition is None


@pytest.mark.skipif(
    not hasattr(signal, "SIGALRM"), reason="The time limit needs SIGALRM."
)
def test_026_b_a_folder_that_vanishes_between_the_two_reads_gives_unknown(
    tmp_path: Path, reading: _Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _create_clone(tmp_path)
    _tag(folder, "DOC/A", 1_620_000_000)
    real_read = home_dashboard.read_document_editions
    read_names: List[bool] = []

    def read_after_removal(*arguments: Any) -> Any:
        # The tags were read: the folder goes before the editions are.
        read_names.append(True)
        shutil.rmtree(folder, ignore_errors=True)
        return real_read(*arguments)

    monkeypatch.setattr(
        home_dashboard, "read_document_editions", read_after_removal
    )

    with _limit_time(20):
        row = reading.read_one(_create_project(folder))

    assert read_names == [True]
    assert row.is_folder_present is True
    assert row.is_edition_known is False
    assert row.latest_edition is None


def test_027_no_read_of_git_starts_without_a_folder_of_git(
    tmp_path: Path, reading: _Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "doc.sdoc").write_text(_create_document("DOC"))
    searched: List[str] = []

    def search(self: GitService, path: str) -> NoReturn:
        del self
        searched.append(path)
        raise AssertionError("Git was read.")

    monkeypatch.setattr(GitService, "repository_root", search)

    row = reading.read_one(_create_project(tmp_path))

    assert searched == []
    assert row.is_choice_waiting is None
    assert row.is_edition_known is False


def test_028_a_reading_that_waits_too_long_gives_unknown_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _create_clone(tmp_path)
    project = _create_project(folder)
    is_blocked = threading.Event()
    release = threading.Event()
    statuses: List[str] = []

    def get_status(path: str) -> ProjectStatus:
        statuses.append(path)
        if len(statuses) == 1:
            is_blocked.set()
            assert release.wait(20)
        return ProjectStatus(SendState.SIGNED_OUT, count=2)

    reader = DashboardReader(git_access=GitAccess(), get_send_status=get_status)
    monkeypatch.setattr(home_dashboard, "LOCK_TIMEOUT_SECONDS", 0.05)
    running = threading.Thread(target=reader.read, args=([project],))
    running.start()
    try:
        assert is_blocked.wait(20)

        rows = reader.read([project])
    finally:
        release.set()
        running.join(20)

    assert len(rows) == 1
    assert rows[0].is_folder_present is True
    assert rows[0].is_unsent_known is False
    assert rows[0].is_choice_waiting is None
    assert rows[0].is_edition_known is False
    assert rows[0].dependencies is None
    assert rows[0].open_comments is None
    # The reading that ran ended: the next one is a real one.
    assert reader.read([project])[0].unsent_count == 2


def test_028_b_the_wait_for_a_reading_is_five_seconds_at_most() -> None:
    assert 0 < home_dashboard.LOCK_TIMEOUT_SECONDS <= 5.0


def test_029_a_reading_that_fails_for_good_still_lets_go_of_the_lock(
    tmp_path: Path, reading: _Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _create_clone(tmp_path)
    project = _create_project(folder)
    monkeypatch.setattr(home_dashboard, "LOCK_TIMEOUT_SECONDS", 0.05)
    real_read_row = DashboardReader._read_row

    def fail(self: DashboardReader, project: DashboardProject) -> NoReturn:
        del self, project
        raise RuntimeError("The row cannot be built.")

    monkeypatch.setattr(DashboardReader, "_read_row", fail)
    with pytest.raises(RuntimeError):
        reading.reader.read([project])
    monkeypatch.setattr(DashboardReader, "_read_row", real_read_row)

    row = reading.read_one(project)

    assert row.is_unsent_known is True
    assert row.is_choice_waiting is False


def test_030_the_cache_of_the_editions_forgets_the_old_folders(
    tmp_path: Path, reading: _Reading, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _create_clone(tmp_path, "first")
    second = _create_clone(tmp_path, "second")
    _tag(first, "DOC/A")
    _tag(second, "DOC/A")
    calls: List[str] = []
    real_read = home_dashboard.read_document_editions

    def read(*arguments: Any) -> Any:
        calls.append("read")
        return real_read(*arguments)

    monkeypatch.setattr(home_dashboard, "read_document_editions", read)
    projects = [
        _create_project(first, "a/first", "First"),
        _create_project(second, "b/second", "Second"),
    ]

    reading.reader.read(projects)
    assert len(calls) == 2
    reading.reader.read(projects)
    assert len(calls) == 2
    reading.reader.read([projects[0]])
    assert len(calls) == 2
    # The second folder was left out of a reading: it is read again.
    reading.reader.read(projects)
    assert len(calls) == 3
