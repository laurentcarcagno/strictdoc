import json
import logging
import os
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from strictdoc.features.dependencies import edition_fetch, edition_updates
from strictdoc.features.dependencies.dependency_file import (
    DEPENDENCIES_FILE_NAME,
    MAXIMUM_FILE_BYTES,
    Dependency,
    DependencyFile,
    save_dependencies,
)
from strictdoc.features.dependencies.edition_fetch import (
    EditionResult,
    EditionService,
    EditionStatus,
    FailureReason,
    MirrorBackend,
    WebMirrorBackend,
    list_remote_editions,
    remove_unused_cache,
)
from strictdoc.features.dependencies.edition_updates import (
    CheckFailure,
    DependencyRefresh,
    refresh_dependencies,
    refresh_web_dependencies,
)
from strictdoc.features.dependencies.locations import (
    find_edition_folder,
    get_dependency_cache_root,
    get_edition_path,
    get_mirror_path,
)
from strictdoc.features.dependencies.update_state import (
    find_next_major,
    get_edition_updates_path,
    read_edition_updates,
)
from strictdoc.features.git_config.config import GitConfig
from tests.unit.strictdoc.features.dependencies.conftest import (
    TOKEN,
    WRONG_TOKEN,
    Upstream,
)
from tests.unit.strictdoc.features.desktop.git_http_server import (
    GitHttpServer,
)

DEPENDENCY = Dependency("SYS", "Sat/ISIS", "SYS-SPEC", "B")
CANDIDATE = replace(DEPENDENCY, edition="C")


@pytest.fixture(autouse=True)
def put_the_token_in_the_environment(
    isolate_the_computer: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del isolate_the_computer
    monkeypatch.setenv("DEP_TOKEN", TOKEN)


def test_601_the_next_major_edition_is_the_highest_one_above() -> None:
    assert find_next_major("B", ["B1", "B2", "C1"]) is None
    assert find_next_major("B", ["C1", "C"]) == "C"
    assert find_next_major("B2", ["B"]) == "B"
    assert find_next_major("B", ["A", "B"]) is None
    assert find_next_major("C", ["D", "E1", "E"]) == "E"
    assert find_next_major("B", ["C", "D", "A"]) == "D"
    assert find_next_major("B", ["c", "", "C!", "C 1", "ZZ9999999999"]) is None
    assert find_next_major("not an edition", ["C"]) is None
    assert find_next_major("B", []) is None


def test_602_only_the_tags_of_the_document_are_editions(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B")
    upstream.tag("SYS-SPEC/C1")
    upstream.tag("SYS-SPEC/C")
    upstream.tag("SYS-SPEC-2/D")
    upstream.tag("sys-spec/E")
    upstream.tag("SYS-SPEC/x1")
    upstream.tag("D")
    upstream.branch("SYS-SPEC/F")
    upstream.ref("refs/SYS-SPEC/G")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)

    remote = list_remote_editions(
        _create_backend(cache_root, server.url),
        DEPENDENCY,
        upstream_url=f"{server.url}/grp/Sat/ISIS.git",
        cache_root=cache_root,
    )

    assert remote.failure is None
    assert remote.is_denied is False
    assert remote.editions == ("B", "C", "C1")


def test_603_a_new_edition_is_fetched_and_noted(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    _publish_edition(upstream, "C", "text of C\n")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)

    refresh = _refresh(project_root, cache_root, server.url)

    assert refresh.messages == ()
    assert [
        (update_.dependency, update_.next_edition)
        for update_ in read_edition_updates(cache_root, [DEPENDENCY])
    ] == [(DEPENDENCY, "C")]
    folder_c = find_edition_folder(cache_root, CANDIDATE)
    assert folder_c is not None
    assert (Path(folder_c) / "doc.sdoc").read_text(encoding="utf8") == (
        "text of C\n"
    )
    folder_b = find_edition_folder(cache_root, DEPENDENCY)
    assert folder_b is not None
    assert (Path(folder_b) / "doc.sdoc").read_text(encoding="utf8") == (
        "text of B\n"
    )
    mirror = get_mirror_path(cache_root, DEPENDENCY.project)
    assert _list_references(mirror) == [
        "refs/tags/SYS-SPEC/B",
        "refs/tags/SYS-SPEC/C",
    ]


def test_604_a_draft_is_never_a_new_edition(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    _publish_edition(upstream, "C1", "text of the draft\n")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)

    refresh = _refresh(project_root, cache_root, server.url)

    assert refresh.messages == ()
    assert read_edition_updates(cache_root, [DEPENDENCY]) == ()
    assert not os.path.exists(get_edition_updates_path(cache_root))
    draft = replace(DEPENDENCY, edition="C1")
    assert find_edition_folder(cache_root, draft) is None
    assert not os.path.exists(get_edition_path(cache_root, draft))
    assert find_edition_folder(cache_root, DEPENDENCY) is not None


def test_605_offline_the_proposal_stays_and_one_connection_is_tried(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    upstream.tag("SYS-DOC/A")
    _publish_edition(upstream, "C", "text of C\n")
    other = Dependency("DOC", "Sat/ISIS", "SYS-DOC", "A")
    project_root = _write_dependencies(tmp_path, DEPENDENCY, other)
    cache_root = _get_cache_root(tmp_path)
    backend = _create_backend(cache_root, server.url)
    _refresh(project_root, cache_root, server.url, backend)
    snapshot = _list_tree(Path(cache_root))
    url = server.url
    server.stop()
    spy = _SpyBackend(backend)

    refresh = _refresh(project_root, cache_root, url, spy)

    assert [
        update_.next_edition
        for update_ in read_edition_updates(cache_root, [DEPENDENCY, other])
    ] == ["C"]
    assert find_edition_folder(cache_root, CANDIDATE) is not None
    assert _list_tree(Path(cache_root)) == snapshot
    assert spy.network_call_count == 1
    assert refresh.check is not None
    assert refresh.check.is_offline is True
    assert [
        (failure_.dependency.alias, failure_.failure)
        for failure_ in refresh.check.failures
    ] == [("DOC", CheckFailure.UNREACHABLE), ("SYS", CheckFailure.UNREACHABLE)]
    assert refresh.has_changed is False


def test_606_a_refused_token_keeps_the_proposal_and_removes_nothing(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    _publish_edition(upstream, "C", "text of C\n")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    _refresh(project_root, cache_root, server.url)
    snapshot = _list_tree(Path(cache_root))
    monkeypatch.setenv("DEP_TOKEN", WRONG_TOKEN)

    refresh = _refresh(project_root, cache_root, server.url)

    assert refresh.check is not None
    assert [failure_.failure for failure_ in refresh.check.failures] == [
        CheckFailure.REFUSED
    ]
    assert len(refresh.messages) > 0
    assert [
        update_.next_edition
        for update_ in read_edition_updates(cache_root, [DEPENDENCY])
    ] == ["C"]
    assert _list_tree(Path(cache_root)) == snapshot
    assert refresh.has_changed is False


def test_616_without_a_token_or_a_server_the_search_is_refused(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    upstream.push()
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    monkeypatch.delenv("DEP_TOKEN")

    refresh = _refresh(project_root, cache_root, server.url)
    assert refresh.check is not None
    assert [failure_.failure for failure_ in refresh.check.failures] == [
        CheckFailure.REFUSED
    ]

    refresh = refresh_dependencies(
        _create_backend(cache_root, "ftp://nowhere.example.org"),
        str(project_root),
        server_url="ftp://nowhere.example.org",
        projects_root="grp",
        cache_root=cache_root,
    )
    assert refresh.check is not None
    assert [failure_.failure for failure_ in refresh.check.failures] == [
        CheckFailure.NO_SERVER
    ]


def test_607_a_state_that_does_not_fit_gives_no_proposal(
    tmp_path: Path,
) -> None:
    cache_root = _get_cache_root(tmp_path)
    path = Path(get_edition_updates_path(cache_root))
    path.parent.mkdir(parents=True)
    valid = {
        "alias": "SYS",
        "project": "Sat/ISIS",
        "document": "SYS-SPEC",
        "edition": "B",
        "next": "C",
    }
    dependencies = [DEPENDENCY]

    def read(entry: Dict[str, str]) -> List[str]:
        path.write_text(
            json.dumps({"version": 1, "updates": [entry]}), encoding="utf8"
        )
        return [
            update_.next_edition
            for update_ in read_edition_updates(cache_root, dependencies)
        ]

    assert read(valid) == ["C"]
    assert read({**valid, "edition": "A"}) == []
    assert read({**valid, "project": "Sat/Other"}) == []
    assert read({**valid, "document": "SYS-DOC"}) == []
    assert read({**valid, "alias": "OTH"}) == []
    assert read({**valid, "next": "C1"}) == []
    assert read({**valid, "next": "B"}) == []
    assert read({**valid, "next": "A"}) == []
    assert read({**valid, "next": "../C"}) == []
    assert read({**valid, "extra": "x"}) == []
    assert read({**valid, "next": 3}) == []  # type: ignore[dict-item]
    # The file itself.
    path.write_text(json.dumps({"version": 2, "updates": []}), encoding="utf8")
    assert read_edition_updates(cache_root, dependencies) == ()
    for text_ in ("{", "[]", "null", "\xff", "[" * 100_000):
        path.write_text(text_, encoding="utf8")
        assert read_edition_updates(cache_root, dependencies) == ()
    path.write_bytes(b"\xff\xfe")
    assert read_edition_updates(cache_root, dependencies) == ()
    path.write_text(
        json.dumps({"version": 1, "updates": [valid]})
        + " " * MAXIMUM_FILE_BYTES,
        encoding="utf8",
    )
    assert read_edition_updates(cache_root, dependencies) == ()
    path.unlink()
    assert read_edition_updates(cache_root, dependencies) == ()
    target = tmp_path / "elsewhere.json"
    target.write_text(
        json.dumps({"version": 1, "updates": [valid]}), encoding="utf8"
    )
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("Links are not made here.")
    assert read_edition_updates(cache_root, dependencies) == ()


def test_608_the_cleaning_keeps_the_proposal_then_drops_it(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    _publish_edition(upstream, "C", "text of C\n")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    backend = _create_backend(cache_root, server.url)
    mirror = get_mirror_path(cache_root, DEPENDENCY.project)
    _refresh(project_root, cache_root, server.url, backend)

    assert remove_unused_cache(backend, str(project_root), cache_root) is True

    assert find_edition_folder(cache_root, CANDIDATE) is not None
    assert find_edition_folder(cache_root, DEPENDENCY) is not None
    assert _list_references(mirror) == [
        "refs/tags/SYS-SPEC/B",
        "refs/tags/SYS-SPEC/C",
    ]

    # The project moves to C: the proposal goes, the tree of B goes.
    moved = DependencyFile((DEPENDENCY,)).set_edition("SYS", "C")
    save_dependencies(str(project_root), moved)
    _refresh(project_root, cache_root, server.url, backend)

    assert read_edition_updates(cache_root, [CANDIDATE]) == ()
    assert not os.path.exists(get_edition_updates_path(cache_root))
    assert not os.path.exists(get_edition_path(cache_root, DEPENDENCY))
    assert find_edition_folder(cache_root, CANDIDATE) is not None
    assert _list_references(mirror) == ["refs/tags/SYS-SPEC/C"]


def test_617_a_proposal_that_follows_another_edition_is_dropped(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    _publish_edition(upstream, "C", "text of C\n")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    backend = _create_backend(cache_root, server.url)
    _refresh(project_root, cache_root, server.url, backend)
    # The file of the dependencies follows A now (the user edited it).
    save_dependencies(
        str(project_root),
        DependencyFile((DEPENDENCY,)).set_edition("SYS", "A"),
    )

    assert remove_unused_cache(backend, str(project_root), cache_root) is True

    assert find_edition_folder(cache_root, CANDIDATE) is None
    assert not os.path.exists(get_edition_path(cache_root, CANDIDATE))


def test_609_the_refresh_tells_when_the_project_has_to_read_again(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    upstream.push()
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    backend = _create_backend(cache_root, server.url)

    assert _refresh(project_root, cache_root, server.url, backend).has_changed
    assert not _refresh(
        project_root, cache_root, server.url, backend
    ).has_changed

    _publish_edition(upstream, "C", "text of C\n")
    assert _refresh(project_root, cache_root, server.url, backend).has_changed
    assert not _refresh(
        project_root, cache_root, server.url, backend
    ).has_changed


def test_610_an_invalid_file_gives_no_request_and_no_state(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    upstream.push()
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    (project_root / DEPENDENCIES_FILE_NAME).write_text("{", encoding="utf8")
    cache_root = _get_cache_root(tmp_path)
    spy = _SpyBackend(_create_backend(cache_root, server.url))

    refresh = _refresh(project_root, cache_root, server.url, spy)

    assert spy.network_call_count == 0
    assert server.seen_credentials == set()
    assert server.unauthenticated_request_count == 0
    assert refresh.has_changed is False
    assert refresh.check is None
    assert not os.path.exists(get_edition_updates_path(cache_root))
    assert not os.path.exists(cache_root)


def test_611_an_absent_file_removes_the_whole_cache(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    _publish_edition(upstream, "C", "text of C\n")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    _refresh(project_root, cache_root, server.url)
    assert os.path.isfile(get_edition_updates_path(cache_root))
    (project_root / DEPENDENCIES_FILE_NAME).unlink()

    refresh = _refresh(project_root, cache_root, server.url)

    assert refresh.check is None
    assert refresh.has_changed is True
    assert not (Path(cache_root) / "dependencies").exists()


def test_612_the_web_takes_the_server_and_the_group_of_the_git_config(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    _publish_edition(upstream, "C", "text of C\n")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    output_dir = str(tmp_path / "output")
    git_config = GitConfig(
        gitlab_url=server.url, group_path="grp", token_env="DEP_TOKEN"
    )

    refresh = refresh_web_dependencies(
        str(project_root), output_dir, git_config
    )

    cache_root = get_dependency_cache_root(output_dir)
    assert refresh.messages == ()
    assert [
        update_.next_edition
        for update_ in read_edition_updates(cache_root, [DEPENDENCY])
    ] == ["C"]
    assert server.seen_credentials == {f"oauth2:{TOKEN}"}

    # Without a Git configuration nothing is asked, nothing is removed.
    server.seen_credentials.clear()
    kept = refresh_web_dependencies(str(project_root), output_dir, None)
    assert kept.check is not None
    assert [failure_.failure for failure_ in kept.check.failures] == [
        CheckFailure.NO_SERVER
    ]
    assert server.seen_credentials == set()
    assert find_edition_folder(cache_root, CANDIDATE) is not None


def test_613_the_token_is_in_no_state_and_no_message(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    _publish_edition(upstream, "C", "text of C\n")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    caplog.set_level(logging.DEBUG)
    refreshes = [_refresh(project_root, cache_root, server.url)]
    monkeypatch.setenv("DEP_TOKEN", WRONG_TOKEN)
    refreshes.append(_refresh(project_root, cache_root, server.url))
    url = server.url
    server.stop()
    monkeypatch.setenv("DEP_TOKEN", TOKEN)
    refreshes.append(_refresh(project_root, cache_root, url))

    state = Path(get_edition_updates_path(cache_root)).read_text(
        encoding="utf8"
    )
    texts = [state, caplog.text]
    for refresh_ in refreshes:
        texts.extend(refresh_.messages)
    assert any(len(refresh_.messages) > 0 for refresh_ in refreshes)
    for text_ in texts:
        assert TOKEN not in text_
        assert WRONG_TOKEN not in text_


def test_614_an_edition_too_large_is_not_proposed(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upstream.commit({"doc.sdoc": "b\n"})
    upstream.tag("SYS-SPEC/B")
    upstream.push()
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    _refresh(project_root, cache_root, server.url)
    _publish_edition(upstream, "C", "c" * 1000 + "\n")
    monkeypatch.setattr(edition_fetch, "MAXIMUM_EDITION_BYTES", 100)

    refresh = _refresh(project_root, cache_root, server.url)

    assert read_edition_updates(cache_root, [DEPENDENCY]) == ()
    assert not os.path.exists(get_edition_updates_path(cache_root))
    assert find_edition_folder(cache_root, CANDIDATE) is None
    assert find_edition_folder(cache_root, DEPENDENCY) is not None
    assert refresh.has_changed is False
    # The user is told why there is no banner.
    assert refresh.messages == (
        (
            "The new edition C of SYS-SPEC is larger than 256 megabytes or "
            "20000 files: it is not offered for the dependency SYS."
        ),
    )


def test_614_b_an_edition_that_cannot_be_fetched_is_told(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upstream.commit({"doc.sdoc": "b\n"})
    upstream.tag("SYS-SPEC/B")
    _publish_edition(upstream, "C", "c\n")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    original = edition_updates.fetch_edition

    def fetch_edition(*arguments: Any, **keywords: Any) -> EditionResult:
        result = original(*arguments, **keywords)
        if result.dependency.edition != "C":
            return result
        shutil.rmtree(get_edition_path(cache_root, CANDIDATE))
        return EditionResult(
            result.dependency,
            EditionStatus.UNAVAILABLE,
            None,
            FailureReason.LOCAL_ERROR,
        )

    monkeypatch.setattr(edition_updates, "fetch_edition", fetch_edition)

    refresh = _refresh(project_root, cache_root, server.url)

    assert read_edition_updates(cache_root, [DEPENDENCY]) == ()
    assert refresh.messages == (
        (
            "The new edition C of SYS-SPEC could not be fetched: it is not "
            "offered for the dependency SYS."
        ),
    )


def test_618_an_edition_that_a_later_search_does_not_see_goes(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B")
    _publish_edition(upstream, "C", "text of C\n")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    _refresh(project_root, cache_root, server.url)
    assert read_edition_updates(cache_root, [DEPENDENCY]) != ()
    upstream.delete_tag("SYS-SPEC/C")

    refresh = _refresh(project_root, cache_root, server.url)

    assert refresh.messages == ()
    assert read_edition_updates(cache_root, [DEPENDENCY]) == ()
    assert find_edition_folder(cache_root, CANDIDATE) is None


class _SpyBackend:
    """A backend that counts the times the network environment is asked."""

    def __init__(self, wrapped: MirrorBackend) -> None:
        self._wrapped: MirrorBackend = wrapped
        self.network_call_count: int = 0

    def create_service(self, mirror_path: str) -> EditionService:
        return self._wrapped.create_service(mirror_path)

    def get_local_environment(self) -> Dict[str, str]:
        return self._wrapped.get_local_environment()

    def get_network_environment(self) -> Optional[Dict[str, Optional[str]]]:
        self.network_call_count += 1
        return self._wrapped.get_network_environment()


def _get_cache_root(base: Path) -> str:
    return get_dependency_cache_root(str(base / "output"))


def _create_backend(cache_root: str, gitlab_url: str) -> WebMirrorBackend:
    return WebMirrorBackend(
        GitConfig(gitlab_url=gitlab_url, token_env="DEP_TOKEN"), cache_root
    )


def _write_dependencies(base: Path, *dependencies: Dependency) -> Path:
    project_root = base / "project"
    project_root.mkdir(exist_ok=True)
    save_dependencies(str(project_root), DependencyFile(tuple(dependencies)))
    return project_root


def _publish_edition(upstream: Upstream, edition: str, text: str) -> None:
    upstream.commit({"doc.sdoc": text})
    upstream.tag(f"SYS-SPEC/{edition}")
    upstream.push()


def _refresh(
    project_root: Path,
    cache_root: str,
    server_url: str,
    backend: Optional[MirrorBackend] = None,
) -> DependencyRefresh:
    return refresh_dependencies(
        backend
        if backend is not None
        else _create_backend(cache_root, server_url),
        str(project_root),
        server_url=server_url,
        projects_root="grp",
        cache_root=cache_root,
    )


def _list_references(mirror: str) -> List[str]:
    result = subprocess.run(
        ["git", "-C", mirror, "for-each-ref", "--format=%(refname)"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return result.stdout.split()


def _list_tree(folder: Path) -> List[str]:
    return sorted(str(path_.relative_to(folder)) for path_ in folder.rglob("*"))
