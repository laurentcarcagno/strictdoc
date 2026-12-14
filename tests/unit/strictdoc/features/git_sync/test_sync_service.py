import subprocess
from pathlib import Path
from typing import Dict, List, Set, Tuple

import pytest
from git import Repo

from strictdoc.features.comments.model import Comment, format_comment
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.git_config.git_service import (
    Author,
    GitService,
    GitServiceError,
)
from strictdoc.features.git_sync import sync_service as sync_module
from strictdoc.features.git_sync.sync_service import (
    CONFLICTS,
    ERROR,
    MERGED,
    NO_REMOTE,
    PULLED,
    UP_TO_DATE,
    SyncService,
)
from strictdoc.helpers.exception import StrictDocException

AUTHOR = Author("Laurent Carcagno", "laurent@example.com")
HEADER = "[DOCUMENT]\nTITLE: Spec\n\n"


def _req(uid: str, statement: str) -> str:
    return (
        f"[REQUIREMENT]\nUID: {uid}\nTITLE: {uid}\n"
        f"STATEMENT: >>>\n{statement}\n<<<\n\n"
    )


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@t", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture
def repos(tmp_path: Path) -> Tuple[Path, Path, Path]:
    """An origin (bare) and two clones, with a document committed."""
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    first = tmp_path / "first"
    _git(tmp_path, "init", "-q", "-b", "main", str(first))
    (first / "a.sdoc").write_text(
        HEADER + _req("R-1", "one") + _req("R-2", "two"), encoding="utf8"
    )
    _git(first, "add", "-A")
    _git(first, "commit", "-q", "-m", "init")
    _git(first, "remote", "add", "origin", str(origin))
    _git(first, "push", "-q", "-u", "origin", "main")
    second = tmp_path / "second"
    _git(tmp_path, "clone", "-q", str(origin), str(second))
    return origin, first, second


def _service(root: Path) -> SyncService:
    return SyncService(GitService(str(root)), GitConfig(), AUTHOR)


def _commit(root: Path, name: str, text: str, message: str) -> None:
    (root / name).write_text(text, encoding="utf8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", message)


def _change(root: Path, old: str, new: str, message: str) -> None:
    path = root / "a.sdoc"
    _commit(
        root,
        "a.sdoc",
        path.read_text(encoding="utf8").replace(old, new),
        message,
    )


def test_001_no_remote(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "a.sdoc").write_text(HEADER, encoding="utf8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "x")
    assert _service(tmp_path).sync().status == NO_REMOTE


def test_002_up_to_date_pushes_nothing_new(
    repos: Tuple[Path, Path, Path],
) -> None:
    _, first, _ = repos
    result = _service(first).sync()
    assert result.status == UP_TO_DATE and result.pushed


def test_003_a_local_commit_is_pushed(repos: Tuple[Path, Path, Path]) -> None:
    origin, first, _ = repos
    _change(first, "one", "one local", "local")
    assert _service(first).sync().pushed
    assert "one local" in _git(origin, "show", "main:a.sdoc")


def test_004_the_server_is_ahead_and_a_fast_forward_pulls(
    repos: Tuple[Path, Path, Path],
) -> None:
    _, first, second = repos
    _change(first, "two", "two server", "server")
    _git(first, "push", "-q")
    result = _service(second).sync()
    assert result.status == PULLED and result.pulled == 1
    assert "two server" in (second / "a.sdoc").read_text(encoding="utf8")


def test_005_changes_on_different_nodes_merge_and_push(
    repos: Tuple[Path, Path, Path],
) -> None:
    origin, first, second = repos
    _change(first, "two", "two server", "server")
    _git(first, "push", "-q")
    _change(second, "one", "one local", "local")
    result = _service(second).sync()
    assert result.status == MERGED and result.pushed
    merged = _git(origin, "show", "main:a.sdoc")
    assert "one local" in merged and "two server" in merged
    assert _git(second, "rev-list", "--merges", "--count", "HEAD") == "1"


def test_006_the_same_node_changed_on_both_sides_waits_for_a_person(
    repos: Tuple[Path, Path, Path],
) -> None:
    origin, first, second = repos
    _change(first, "one", "one server", "server")
    _git(first, "push", "-q")
    _change(second, "one", "one local", "local")
    service = _service(second)
    result = service.sync()
    assert result.status == CONFLICTS and result.conflicts == ["a.sdoc"]
    assert not result.pushed
    assert service.service.merge_in_progress(str(second))
    # The server still has its own version.
    assert "one server" in _git(origin, "show", "main:a.sdoc")

    loaded = service.conflict_file("a.sdoc")
    [index] = loaded.conflict_indexes
    assert "one server" in loaded.regions[index].server_text
    assert "one local" in loaded.regions[index].local_text

    done = service.finish(
        {"a.sdoc": {index: loaded.regions[index].choice_text("server")}}
    )
    assert done.status == MERGED and done.pushed
    merged = _git(origin, "show", "main:a.sdoc")
    assert "one server" in merged and "one local" not in merged
    assert not service.service.merge_in_progress(str(second))


def test_007_finish_refuses_a_missing_choice_and_a_broken_document(
    repos: Tuple[Path, Path, Path],
) -> None:
    _, first, second = repos
    _change(first, "one", "one server", "server")
    _git(first, "push", "-q")
    _change(second, "one", "one local", "local")
    service = _service(second)
    service.sync()
    with pytest.raises(StrictDocException, match="without a choice"):
        service.finish({})
    [index] = service.conflict_file("a.sdoc").conflict_indexes
    with pytest.raises(StrictDocException, match="not a valid document"):
        service.finish({"a.sdoc": {index: "[REQUIREMENT]\nUID: R-1\nBROKEN"}})
    assert service.service.merge_in_progress(str(second))


def test_008_abort_goes_back_to_the_local_state(
    repos: Tuple[Path, Path, Path],
) -> None:
    _, first, second = repos
    _change(first, "one", "one server", "server")
    _git(first, "push", "-q")
    _change(second, "one", "one local", "local")
    service = _service(second)
    service.sync()
    service.abort()
    assert not service.service.merge_in_progress(str(second))
    assert "one local" in (second / "a.sdoc").read_text(encoding="utf8")


def test_009_a_conflict_outside_a_document_abandons_the_merge(
    repos: Tuple[Path, Path, Path],
) -> None:
    _, first, second = repos
    _commit(first, "notes.txt", "server\n", "server notes")
    _git(first, "push", "-q")
    _commit(second, "notes.txt", "local\n", "local notes")
    service = _service(second)
    result = service.sync()
    assert result.status == ERROR and "notes.txt" in result.message
    assert not service.service.merge_in_progress(str(second))


def test_010_uncommitted_changes_are_saved_first(
    repos: Tuple[Path, Path, Path],
) -> None:
    origin, _, second = repos
    (second / "b.sdoc").write_text(
        HEADER + _req("R-9", "nine"), encoding="utf8"
    )
    assert _service(second).sync().pushed
    assert "R-9" in _git(origin, "show", "main:b.sdoc")


def test_011_conflicts_of_two_documents_are_listed(
    repos: Tuple[Path, Path, Path],
) -> None:
    _, first, second = repos
    for root, word in ((first, "server"), (second, "local")):
        _change(root, "one", f"one {word}", word)
        _change(root, "two", f"two {word}", word + "2")
    _git(first, "push", "-q")
    service = _service(second)
    assert service.sync().status == CONFLICTS
    assert service.conflict_paths() == ["a.sdoc"]
    assert len(service.conflict_file("a.sdoc").conflict_indexes) >= 1


def test_012_keeping_both_sides_of_the_same_node_is_refused(
    repos: Tuple[Path, Path, Path],
) -> None:
    _, first, second = repos
    _change(first, "one", "one server", "server")
    _git(first, "push", "-q")
    _change(second, "one", "one local", "local")
    service = _service(second)
    service.sync()
    [index] = service.conflict_file("a.sdoc").conflict_indexes
    region = service.conflict_file("a.sdoc").regions[index]
    with pytest.raises(StrictDocException, match="twice"):
        service.resolve("a.sdoc", {index: region.choice_text("both")})
    assert service.service.merge_in_progress(str(second))


def test_013_resolve_then_complete_handles_one_document_at_a_time(
    repos: Tuple[Path, Path, Path],
) -> None:
    origin, first, second = repos
    _change(first, "one", "one server", "server")
    _git(first, "push", "-q")
    _change(second, "one", "one local", "local")
    service = _service(second)
    service.sync()
    loaded = service.conflict_file("a.sdoc")
    [index] = loaded.conflict_indexes
    edited = loaded.regions[index].server_text.replace(
        "one server", "edited by hand"
    )
    service.resolve("a.sdoc", {index: edited})
    result = service.complete()
    assert result.status == MERGED and result.pushed
    assert "edited by hand" in _git(origin, "show", "main:a.sdoc")


def test_014_a_comment_and_a_change_of_the_same_node_merge_and_push(
    repos: Tuple[Path, Path, Path],
) -> None:
    origin, first, second = repos
    # The colleague adds a field where the comment goes: Git stops there.
    _change(
        first,
        "one\n<<<\n",
        "one server\n<<<\nRATIONALE: Because.\n",
        "server",
    )
    _git(first, "push", "-q")
    comment = format_comment(
        Comment(
            body="A remark.",
            id="c0ffee01",
            author="anna",
            date="2026-01-01T00:00:00Z",
        )
    )
    _change(
        second,
        "one\n<<<\n",
        f"one\n<<<\nCOMMENT: >>>\n{comment}\n<<<\n",
        "comment",
    )

    result = _service(second).sync()

    assert result.status == MERGED and result.pushed
    merged = _git(origin, "show", "main:a.sdoc")
    assert "one server" in merged and "Because." in merged
    assert "id=c0ffee01" in merged and "A remark." in merged
    assert _git(second, "rev-list", "--merges", "--count", "HEAD") == "1"


MARKDOWN_HEADER = "# Spec\n\nIntro text.\n\n"
COMMENT = format_comment(
    Comment(
        body="A remark.",
        id="c0ffee01",
        author="anna",
        date="2026-01-01T00:00:00Z",
    )
)


def _make_node(extension: str, uid: str, statement: str, comment: bool) -> str:
    if extension == "sdoc":
        note = f"COMMENT: >>>\n{COMMENT}\n<<<\n" if comment else ""
        return (
            f"[REQUIREMENT]\nUID: {uid}\nTITLE: {uid}\n"
            f"STATEMENT: >>>\n{statement}\n<<<\n{note}\n"
        )
    note = f"\n**Comment**:\n\n{COMMENT}\n" if comment else ""
    return f"## {uid}\n\n**UID**: {uid}\n\n**Statement**: {statement}\n{note}\n"


def _make_document(extension: str, *nodes: str) -> str:
    return (HEADER if extension == "sdoc" else MARKDOWN_HEADER) + "".join(nodes)


def _write_documents(
    root: Path, extension: str, first: str, second: str
) -> None:
    (root / f"a.{extension}").write_text(first, encoding="utf8")
    (root / f"b.{extension}").write_text(second, encoding="utf8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "change")


def _make_two_documents(
    tmp_path: Path, extension: str
) -> Tuple[Path, Path, Path]:
    """An origin and two clones; R-1, R-2 and R-3 are in a, B-1 is in b."""
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    first = tmp_path / "first"
    _git(tmp_path, "init", "-q", "-b", "main", str(first))
    _write_documents(
        first,
        extension,
        _make_document(
            extension,
            _make_node(extension, "R-1", "one", False),
            _make_node(extension, "R-2", "two", False),
            _make_node(extension, "R-3", "three", False),
        ),
        _make_document(extension, _make_node(extension, "B-1", "bee", False)),
    )
    _git(first, "remote", "add", "origin", str(origin))
    _git(first, "push", "-q", "-u", "origin", "main")
    second = tmp_path / "second"
    _git(tmp_path, "clone", "-q", str(origin), str(second))
    return origin, first, second


def _move_second_node(root: Path, extension: str) -> None:
    """R-2 leaves a and goes to the end of b."""
    _write_documents(
        root,
        extension,
        _make_document(
            extension,
            _make_node(extension, "R-1", "one", False),
            _make_node(extension, "R-3", "three", False),
        ),
        _make_document(
            extension,
            _make_node(extension, "B-1", "bee", False),
            _make_node(extension, "R-2", "two", False),
        ),
    )


def _comment_second_node(root: Path, extension: str) -> None:
    _write_documents(
        root,
        extension,
        _make_document(
            extension,
            _make_node(extension, "R-1", "one", False),
            _make_node(extension, "R-2", "two", True),
            _make_node(extension, "R-3", "three", False),
        ),
        (root / f"b.{extension}").read_text(encoding="utf8"),
    )


@pytest.mark.parametrize("extension", ["sdoc", "md"])
@pytest.mark.parametrize("moved_is_local", [True, False])
def test_015_a_commented_node_moved_to_another_document_waits_for_a_person(
    tmp_path: Path, extension: str, moved_is_local: bool
) -> None:
    origin, first, second = _make_two_documents(tmp_path, extension)
    mover, commenter = (second, first) if moved_is_local else (first, second)
    _move_second_node(mover, extension)
    _comment_second_node(commenter, extension)
    if moved_is_local:
        _git(commenter, "push", "-q")
    else:
        _git(mover, "push", "-q")

    sent = _git(origin, "rev-parse", "main")

    service = _service(second)
    result = service.sync()

    assert result.status == CONFLICTS and not result.pushed
    assert result.conflicts == [f"a.{extension}"]
    assert service.service.merge_in_progress(str(second))
    assert _git(origin, "rev-parse", "main") == sent


@pytest.mark.parametrize("extension", ["sdoc", "md"])
def test_016_a_commented_node_removed_from_the_project_stays_removed(
    tmp_path: Path, extension: str
) -> None:
    origin, first, second = _make_two_documents(tmp_path, extension)
    _write_documents(
        first,
        extension,
        _make_document(
            extension,
            _make_node(extension, "R-1", "one", False),
            _make_node(extension, "R-3", "three", False),
        ),
        (first / f"b.{extension}").read_text(encoding="utf8"),
    )
    _git(first, "push", "-q")
    _comment_second_node(second, extension)

    result = _service(second).sync()

    assert result.status == MERGED and result.pushed
    merged = _git(origin, "show", f"main:a.{extension}")
    assert "R-2" not in merged and "c0ffee01" not in merged


def _make_plain_node(extension: str, statement: str, comment: bool) -> str:
    """A node that has no MID and no UID."""
    if extension == "sdoc":
        note = f"COMMENT: >>>\n{COMMENT}\n<<<\n" if comment else ""
        return f"[TEXT]\nSTATEMENT: >>>\n{statement}\n<<<\n{note}\n"
    note = f"\n**Comment**:\n\n{COMMENT}\n" if comment else ""
    return f"## Plain\n\n**Statement**: {statement}\n{note}\n"


def _make_single_document(
    tmp_path: Path, extension: str, document: str
) -> Tuple[Path, Path, Path]:
    """An origin and two clones; one document, a, committed."""
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    first = tmp_path / "first"
    _git(tmp_path, "init", "-q", "-b", "main", str(first))
    _commit(first, f"a.{extension}", document, "init")
    _git(first, "remote", "add", "origin", str(origin))
    _git(first, "push", "-q", "-u", "origin", "main")
    second = tmp_path / "second"
    _git(tmp_path, "clone", "-q", str(origin), str(second))
    return origin, first, second


@pytest.mark.parametrize("extension", ["sdoc", "md"])
@pytest.mark.parametrize("moved_is_local", [True, False])
def test_017_a_commented_node_renamed_and_moved_waits_for_a_person(
    tmp_path: Path, extension: str, moved_is_local: bool
) -> None:
    # Case A of E4-2: one side renames the UID of R-2 and moves it, the other
    # side comments R-2. The comment has no place left: a person decides.
    nodes = [
        _make_node(extension, uid_, f"statement {uid_}", False)
        for uid_ in ("R-1", "R-2", "R-3", "R-4")
    ]
    origin, first, second = _make_single_document(
        tmp_path, extension, _make_document(extension, *nodes)
    )
    mover, commenter = (second, first) if moved_is_local else (first, second)
    name = f"a.{extension}"
    _commit(
        mover,
        name,
        _make_document(
            extension,
            nodes[0],
            nodes[2],
            nodes[3],
            _make_node(extension, "R-20", "statement R-2", False),
        ),
        "rename and move",
    )
    _commit(
        commenter,
        name,
        _make_document(
            extension,
            nodes[0],
            _make_node(extension, "R-2", "statement R-2", True),
            nodes[2],
            nodes[3],
        ),
        "comment",
    )
    _git(first, "push", "-q")
    sent = _git(origin, "rev-parse", "main")

    result = _service(second).sync()

    assert result.status == CONFLICTS and not result.pushed
    assert result.conflicts == [name]
    assert _git(origin, "rev-parse", "main") == sent


@pytest.mark.parametrize("extension", ["sdoc", "md"])
@pytest.mark.parametrize("moved_is_local", [True, False])
def test_018_a_commented_text_changed_and_moved_waits_for_a_person(
    tmp_path: Path, extension: str, moved_is_local: bool
) -> None:
    # Case B of E4-2: a node without MID and UID is changed and moved by one
    # side, and commented by the other side.
    requirements = [
        _make_node(extension, uid_, f"statement {uid_}", False)
        for uid_ in ("R-1", "R-3", "R-4")
    ]
    origin, first, second = _make_single_document(
        tmp_path,
        extension,
        _make_document(
            extension,
            requirements[0],
            _make_plain_node(extension, "Intro.", False),
            requirements[1],
            requirements[2],
        ),
    )
    mover, commenter = (second, first) if moved_is_local else (first, second)
    name = f"a.{extension}"
    _commit(
        mover,
        name,
        _make_document(
            extension,
            *requirements,
            _make_plain_node(extension, "Intro, changed.", False),
        ),
        "change and move",
    )
    _commit(
        commenter,
        name,
        _make_document(
            extension,
            requirements[0],
            _make_plain_node(extension, "Intro.", True),
            requirements[1],
            requirements[2],
        ),
        "comment",
    )
    _git(first, "push", "-q")
    sent = _git(origin, "rev-parse", "main")

    result = _service(second).sync()

    assert result.status == CONFLICTS and not result.pushed
    assert result.conflicts == [name]
    assert _git(origin, "rev-parse", "main") == sent


@pytest.mark.parametrize("extension", ["sdoc", "md"])
@pytest.mark.parametrize("choose_b_first", [False, True])
def test_019_the_order_of_the_choices_between_documents_changes_nothing(
    tmp_path: Path, extension: str, choose_b_first: bool
) -> None:
    # The colleague moves R-2 from a to b. The user comments R-2 in a and
    # adds R-9 to b, where the colleague added R-2. Both documents are in
    # conflict. Choosing the local text for b must not turn the conflict of a
    # into a removal of R-2: the nodes of b are the ones of both commits, not
    # the ones that the choices wrote.
    origin, first, second = _make_two_documents(tmp_path, extension)
    _move_second_node(first, extension)
    _git(first, "push", "-q")
    _write_documents(
        second,
        extension,
        _make_document(
            extension,
            _make_node(extension, "R-1", "one", False),
            _make_node(extension, "R-2", "two", True),
            _make_node(extension, "R-3", "three", False),
        ),
        _make_document(
            extension,
            _make_node(extension, "B-1", "bee", False),
            _make_node(extension, "R-9", "nine", False),
        ),
    )
    service = _service(second)

    result = service.sync()

    assert result.status == CONFLICTS
    assert result.conflicts == [f"a.{extension}", f"b.{extension}"]
    order = list(
        reversed(result.conflicts) if choose_b_first else result.conflicts
    )
    for relative_ in order:
        loaded = service.conflict_file(relative_)
        assert len(loaded.conflict_indexes) > 0
        service.resolve(
            relative_,
            {
                index_: loaded.regions[index_].local_text
                for index_ in loaded.conflict_indexes
            },
        )
    assert service.complete().status == MERGED
    merged_a = _git(origin, "show", f"main:a.{extension}")
    merged_b = _git(origin, "show", f"main:b.{extension}")
    assert "R-2" in merged_a and "c0ffee01" in merged_a
    assert "R-9" in merged_b and "R-2" not in merged_b


@pytest.mark.parametrize("extension", ["sdoc", "md"])
def test_020_a_node_without_identity_moved_and_changed_is_taken_for_a_removal(
    tmp_path: Path, extension: str
) -> None:
    # A limit that the merge accepts: with no MID and no UID, the changed node
    # in the other document is a new node, not the one that was commented. The
    # node is removed from a, with the comment of the other side.
    origin, first, second = _make_two_documents(tmp_path, extension)
    plain = _make_plain_node(extension, "Opening.", False)
    commented = _make_plain_node(extension, "Opening.", True)
    changed = _make_plain_node(extension, "Opening, changed.", False)
    requirements = [
        _make_node(extension, uid_, f"statement {uid_}", False)
        for uid_ in ("R-1", "R-3")
    ]
    _write_documents(
        first,
        extension,
        _make_document(extension, requirements[0], plain, requirements[1]),
        _make_document(extension, _make_node(extension, "B-1", "bee", False)),
    )
    _git(first, "push", "-q")
    _git(second, "pull", "-q", "--ff-only")
    _write_documents(
        first,
        extension,
        _make_document(extension, *requirements),
        _make_document(
            extension, _make_node(extension, "B-1", "bee", False), changed
        ),
    )
    _git(first, "push", "-q")
    _write_documents(
        second,
        extension,
        _make_document(extension, requirements[0], commented, requirements[1]),
        (second / f"b.{extension}").read_text(encoding="utf8"),
    )

    result = _service(second).sync()

    assert result.status == MERGED and result.pushed
    merged = _git(origin, "show", f"main:a.{extension}")
    assert "Opening" not in merged and "c0ffee01" not in merged


@pytest.mark.parametrize("extension", ["sdoc", "md"])
def test_021_the_documents_of_the_project_are_read_once_for_the_merge(
    tmp_path: Path, extension: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # One reading of the commit of each side, whatever the number of documents
    # in conflict and of requests that look at them.
    reads: List[str] = []
    read = sync_module._read_commit_identities  # noqa: SLF001

    def count_reads(repo: Repo, revision: str) -> Dict[str, Set[str]]:
        reads.append(revision)
        return read(repo, revision)

    monkeypatch.setattr(sync_module, "_read_commit_identities", count_reads)
    _, first, second = _make_two_documents(tmp_path, extension)
    _move_second_node(first, extension)
    _git(first, "push", "-q")
    _write_documents(
        second,
        extension,
        _make_document(
            extension,
            _make_node(extension, "R-1", "one", False),
            _make_node(extension, "R-2", "two", True),
            _make_node(extension, "R-3", "three", False),
        ),
        _make_document(
            extension,
            _make_node(extension, "B-1", "bee", False),
            _make_node(extension, "R-9", "nine", False),
        ),
    )
    service = _service(second)

    result = service.sync()
    for relative_ in result.conflicts:
        service.conflict_file(relative_)
        service.conflict_file(relative_)

    assert len(result.conflicts) == 2
    assert len(reads) == 2
    assert len(set(reads)) == 2


@pytest.mark.parametrize("extension", ["sdoc", "md"])
def test_022_a_file_that_git_does_not_track_is_not_a_document_of_the_project(
    tmp_path: Path, extension: str
) -> None:
    # An export of the project holds a copy of every node. It is ignored by
    # Git: the node removed by the colleague is not "moved" there.
    origin, first, second = _make_two_documents(tmp_path, extension)
    _write_documents(
        first,
        extension,
        _make_document(
            extension,
            _make_node(extension, "R-1", "one", False),
            _make_node(extension, "R-3", "three", False),
        ),
        (first / f"b.{extension}").read_text(encoding="utf8"),
    )
    _git(first, "push", "-q")
    _comment_second_node(second, extension)
    _commit(second, ".gitignore", "output/\n", "ignore the export")
    (second / "output").mkdir()
    (second / "output" / f"copy.{extension}").write_text(
        _make_document(extension, _make_node(extension, "R-2", "two", False)),
        encoding="utf8",
    )

    result = _service(second).sync()

    assert result.status == MERGED and result.pushed
    merged = _git(origin, "show", f"main:a.{extension}")
    assert "R-2" not in merged and "c0ffee01" not in merged


@pytest.mark.parametrize("extension", ["sdoc", "md"])
def test_023_a_failed_reading_of_the_nodes_abandons_the_merge(
    tmp_path: Path, extension: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    origin, first, second = _make_two_documents(tmp_path, extension)
    _move_second_node(first, extension)
    _git(first, "push", "-q")
    _comment_second_node(second, extension)
    sent = _git(origin, "rev-parse", "main")

    def fail(*_: object) -> Dict[str, Set[str]]:
        raise GitServiceError("read failed")

    monkeypatch.setattr(sync_module, "_read_commit_identities", fail)
    service = _service(second)

    result = service.sync()

    assert result.status == ERROR and not result.pushed
    assert not service.service.merge_in_progress(str(second))
    assert "<<<<<<<" not in (second / f"a.{extension}").read_text(
        encoding="utf8"
    )
    assert _git(origin, "rev-parse", "main") == sent


@pytest.mark.parametrize("extension", ["sdoc", "md"])
def test_024_a_new_merge_of_the_same_service_reads_the_nodes_again(
    tmp_path: Path, extension: str
) -> None:
    # R-2 moves to b, the user comments it: the merge waits. After abort, the
    # colleague removes R-2 from the project: the answer kept for the first
    # merge (R-2 is in b) would still make a conflict.
    _, first, second = _make_two_documents(tmp_path, extension)
    _move_second_node(first, extension)
    _git(first, "push", "-q")
    _comment_second_node(second, extension)
    service = _service(second)
    assert service.sync().status == CONFLICTS
    service.abort()

    _write_documents(
        first,
        extension,
        _make_document(
            extension,
            _make_node(extension, "R-1", "one", False),
            _make_node(extension, "R-3", "three", False),
        ),
        _make_document(extension, _make_node(extension, "B-1", "bee", False)),
    )
    _git(first, "push", "-q")

    result = service.sync()

    assert result.status == MERGED and result.pushed
