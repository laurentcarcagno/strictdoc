import json
import logging
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from git import Git, GitCommandError

from strictdoc.features.dependencies import edition_fetch
from strictdoc.features.dependencies.dependency_file import (
    DEPENDENCIES_FILE_NAME,
    Dependency,
    DependencyFile,
    save_dependencies,
)
from strictdoc.features.dependencies.edition_fetch import (
    DependencyFetch,
    EditionResult,
    EditionService,
    EditionStatus,
    FailureReason,
    GitFailure,
    MirrorBackend,
    WebMirrorBackend,
    build_web_network_environment,
    classify_git_failure,
    fetch_dependencies,
    fetch_edition,
    fetch_web_dependencies,
)
from strictdoc.features.dependencies.locations import (
    CURRENT_FILE_NAME,
    find_edition_folder,
    get_dependency_cache_root,
    get_edition_path,
    get_mirror_path,
)
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.i18n import i18n
from tests.unit.strictdoc.features.dependencies.conftest import (
    TOKEN,
    WRONG_TOKEN,
    RedirectServer,
    Upstream,
)
from tests.unit.strictdoc.features.desktop.git_http_server import (
    GitHttpServer,
)

DEPENDENCY = Dependency("SYS", "Sat/ISIS", "SYS-SPEC", "B1")
POSIX_ONLY = pytest.mark.skipif(
    sys.platform == "win32", reason="Hooks and links are for POSIX systems."
)


@pytest.fixture(autouse=True)
def put_the_token_in_the_environment(
    isolate_the_computer: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del isolate_the_computer
    monkeypatch.setenv("DEP_TOKEN", TOKEN)


def test_201_an_edition_is_fetched_into_a_mirror_and_extracted(
    tmp_path: Path, upstream: Upstream
) -> None:
    first = upstream.commit({"doc.sdoc": "text of B1\n"})
    upstream.tag("SYS-SPEC/B1")
    second = upstream.commit({"doc.sdoc": "text of B\n"})
    upstream.tag("SYS-SPEC/B", second)
    # On the commit that is fetched: Git would follow it without --no-tags.
    upstream.tag("OTHER/A", first)
    upstream.commit({"doc.sdoc": "text of the branch\n"})
    upstream.push()
    cache_root = _get_cache_root(tmp_path)

    result = _fetch(upstream.file_url, cache_root)

    assert result.status is EditionStatus.FETCHED
    assert result.message == ""
    edition_path = get_edition_path(cache_root, DEPENDENCY)
    assert result.folder == os.path.join(edition_path, first)
    assert (Path(edition_path) / first / "doc.sdoc").read_text(
        encoding="utf8"
    ) == "text of B1\n"
    assert find_edition_folder(cache_root, DEPENDENCY) == result.folder
    mirror = get_mirror_path(cache_root, DEPENDENCY.project)
    assert _list_references(mirror) == ["refs/tags/SYS-SPEC/B1"]
    assert os.path.isfile(os.path.join(mirror, ".git", "shallow"))


def test_202_the_cache_names_come_from_hashes_only(
    tmp_path: Path, upstream: Upstream
) -> None:
    commit = upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)

    result = _fetch(upstream.file_url, cache_root)

    assert result.status is EditionStatus.FETCHED
    dependencies_path = Path(cache_root) / "dependencies"
    assert sorted(path_.name for path_ in dependencies_path.iterdir()) == [
        "editions",
        "hooks",
        "mirrors",
    ]
    (edition_folder,) = list((dependencies_path / "editions").iterdir())
    (mirror_folder,) = list((dependencies_path / "mirrors").iterdir())
    assert re.fullmatch(r"[0-9a-f]{24}", edition_folder.name) is not None
    assert re.fullmatch(r"[0-9a-f]{24}\.git", mirror_folder.name) is not None
    children = sorted(path_.name for path_ in edition_folder.iterdir())
    assert children == sorted([CURRENT_FILE_NAME, commit])
    assert [path_.name for path_ in mirror_folder.iterdir()] == [".git"]
    assert list((dependencies_path / "hooks").iterdir()) == []
    names = [edition_folder.name, mirror_folder.name, *children]
    for text_ in ("SYS", "Sat", "ISIS", "SPEC", "B1"):
        assert not any(text_ in name_ for name_ in names)


def test_203_the_tag_is_read_by_its_exact_name(
    tmp_path: Path, upstream: Upstream
) -> None:
    tagged = upstream.commit({"doc.sdoc": "text of the tag\n"})
    upstream.tag("SYS-SPEC/B1")
    other = upstream.commit({"doc.sdoc": "text of another commit\n"})
    upstream.branch("SYS-SPEC/B1", other)
    upstream.branch("refs/tags/SYS-SPEC/B1", other)
    upstream.ref("refs/SYS-SPEC/B1", other)
    upstream.push()
    cache_root = _get_cache_root(tmp_path)

    result = _fetch(upstream.file_url, cache_root)

    assert result.status is EditionStatus.FETCHED
    assert result.folder is not None
    assert os.path.basename(result.folder) == tagged
    assert (Path(result.folder) / "doc.sdoc").read_text(
        encoding="utf8"
    ) == "text of the tag\n"

    upstream.delete_tag("SYS-SPEC/B1")
    other_root = _get_cache_root(tmp_path / "other")
    missing = _fetch(upstream.file_url, other_root)

    assert missing.status is EditionStatus.MISSING_TAG
    assert missing.folder is None


def test_204_a_tag_absent_upstream_gives_a_message_and_keeps_nothing(
    tmp_path: Path, upstream: Upstream
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.push()
    cache_root = _get_cache_root(tmp_path)

    never = _fetch(upstream.file_url, cache_root)

    assert never.status is EditionStatus.MISSING_TAG
    assert never.message == (
        "The project Sat/ISIS has no edition B1 of the document "
        "SYS-SPEC: the dependency SYS is not shown."
    )

    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    assert _fetch(upstream.file_url, cache_root).is_available is True
    mirror = get_mirror_path(cache_root, DEPENDENCY.project)
    assert _list_references(mirror) == ["refs/tags/SYS-SPEC/B1"]

    upstream.delete_tag("SYS-SPEC/B1")
    removed = _fetch(upstream.file_url, cache_root)

    assert removed.status is EditionStatus.MISSING_TAG
    assert _list_references(mirror) == []
    assert not os.path.exists(get_edition_path(cache_root, DEPENDENCY))
    assert find_edition_folder(cache_root, DEPENDENCY) is None


def test_205_an_unknown_repository_is_denied_and_the_cache_is_removed(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)
    url = f"{server.url}/grp/Sat/ISIS.git"
    backend = _create_backend(cache_root, server.url)
    assert _fetch(url, cache_root, backend).is_available is True

    shutil.rmtree(upstream.bare_path)
    result = _fetch(url, cache_root, backend)

    assert result.status is EditionStatus.DENIED
    assert result.folder is None
    assert result.message == (
        "The project Sat/ISIS cannot be found on GitLab, or you have no "
        "access to it: the dependency SYS is not shown."
    )
    assert not os.path.exists(get_mirror_path(cache_root, "Sat/ISIS"))
    assert not os.path.exists(get_edition_path(cache_root, DEPENDENCY))


@pytest.mark.parametrize(
    ("stderr", "expected"),
    [
        (
            (
                "fatal: unable to access 'https://h/x.git/': The requested URL "
                "returned error: 403"
            ),
            GitFailure.DENIED,
        ),
        (
            (
                "fatal: unable to access 'https://h/x.git/': The requested URL "
                "returned error: 404"
            ),
            GitFailure.DENIED,
        ),
        (
            "fatal: repository 'https://h/x.git/' not found",
            GitFailure.DENIED,
        ),
        (
            "remote: The project you were looking for could not be found",
            GitFailure.DENIED,
        ),
        (
            "fatal: '/x' does not appear to be a git repository",
            GitFailure.DENIED,
        ),
        (
            (
                "fatal: unable to access 'https://h/x.git/': The requested URL "
                "returned error: 401"
            ),
            GitFailure.AUTHENTICATION,
        ),
        (
            "fatal: Authentication failed for 'https://h/x.git/'",
            GitFailure.AUTHENTICATION,
        ),
        ("remote: HTTP Basic: Access denied", GitFailure.AUTHENTICATION),
        (
            (
                "fatal: could not read Username for 'https://h': terminal "
                "prompts disabled"
            ),
            GitFailure.AUTHENTICATION,
        ),
        ("fatal: Could not resolve host: h", GitFailure.UNREACHABLE),
        (
            (
                "fatal: unable to access 'https://h/': Failed to connect to h "
                "port 443"
            ),
            GitFailure.UNREACHABLE,
        ),
        ("fatal: Connection timed out", GitFailure.UNREACHABLE),
        ("", GitFailure.UNREACHABLE),
        ("fatal: cannot lock ref 'refs/tags/x'", GitFailure.LOCAL),
        (
            "fatal: Unable to create '/m/.git/shallow.lock': File exists.",
            GitFailure.LOCAL,
        ),
        (
            (
                "fatal: Unable to create '/m/.git/refs/tags/x.lock': File "
                "exists.\n\nAnother git process seems to be running in this "
                "repository"
            ),
            GitFailure.LOCAL,
        ),
    ],
)
def test_206_the_failures_of_git_are_classified(
    stderr: str, expected: GitFailure
) -> None:
    assert classify_git_failure(stderr) is expected


def test_207_offline_the_last_extracted_edition_is_kept(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.tag("SYS-DOC/A")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)
    base_url = server.url
    url = f"{base_url}/grp/Sat/ISIS.git"
    backend = _create_backend(cache_root, base_url)
    fetched = _fetch(url, cache_root, backend)
    assert fetched.status is EditionStatus.FETCHED
    server.stop()

    kept = _fetch(url, cache_root, backend)

    assert kept.status is EditionStatus.KEPT
    assert kept.reason is FailureReason.UNREACHABLE
    assert kept.folder == fetched.folder
    assert kept.message == (
        "GitLab cannot be reached: the dependency SYS shows the edition B1 "
        "of SYS-SPEC fetched before."
    )
    # Without the mirror, the extraction itself is what stays.
    shutil.rmtree(get_mirror_path(cache_root, DEPENDENCY.project))
    assert _fetch(url, cache_root, backend).folder == fetched.folder
    never = _fetch(
        url,
        cache_root,
        backend,
        Dependency("SYS", "Sat/ISIS", "SYS-SPEC", "B2"),
    )
    assert never.status is EditionStatus.UNAVAILABLE
    assert never.reason is FailureReason.UNREACHABLE
    assert never.folder is None

    project_root = tmp_path / "project"
    project_root.mkdir()
    save_dependencies(
        str(project_root),
        DependencyFile(
            (DEPENDENCY, Dependency("DOC", "Sat/ISIS", "SYS-DOC", "A"))
        ),
    )
    spy = _SpyBackend(backend)
    fetch = fetch_dependencies(
        spy,
        str(project_root),
        server_url=base_url,
        projects_root="grp",
        cache_root=cache_root,
    )

    assert [result_.status for result_ in fetch.results] == [
        EditionStatus.UNAVAILABLE,
        EditionStatus.KEPT,
    ]
    assert spy.network_call_count == 1


def test_208_web_the_token_goes_only_to_the_configured_server(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    redirect_server: RedirectServer,
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    output_dir = tmp_path / "output"

    # The configured server sends Git to another origin: no token goes there.
    redirected = fetch_web_dependencies(
        str(project_root),
        str(tmp_path / "redirected"),
        GitConfig(
            gitlab_url=redirect_server.url,
            token_env="DEP_TOKEN",
            group_path="grp",
        ),
    )

    assert redirect_server.request_count > 0
    assert server.unauthenticated_request_count > 0
    assert server.seen_credentials == set()
    assert redirected.results[0].status is EditionStatus.UNAVAILABLE
    assert redirected.results[0].reason is FailureReason.AUTHENTICATION

    fetch = fetch_web_dependencies(
        str(project_root),
        str(output_dir),
        GitConfig(
            gitlab_url=server.url, token_env="DEP_TOKEN", group_path="grp"
        ),
    )

    assert [result_.status for result_ in fetch.results] == [
        EditionStatus.FETCHED
    ]
    assert fetch.cleaned is True
    assert server.seen_credentials == {f"oauth2:{TOKEN}"}
    cache_root = get_dependency_cache_root(str(output_dir))
    assert (
        find_edition_folder(cache_root, DEPENDENCY) == fetch.results[0].folder
    )


def test_209_the_token_is_in_no_output_log_configuration_or_file(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    output_dir = tmp_path / "output"
    cache_root = get_dependency_cache_root(str(output_dir))
    backend = _create_backend(cache_root, server.url)
    gone = Dependency("GONE", "Sat/Gone", "SYS-SPEC", "B1")
    messages: List[str] = []

    success = _fetch(f"{server.url}/grp/Sat/ISIS.git", cache_root, backend)
    unknown = _fetch(
        f"{server.url}/grp/Sat/Gone.git", cache_root, backend, gone
    )
    monkeypatch.setenv("DEP_TOKEN", WRONG_TOKEN)
    refused = _fetch(f"{server.url}/grp/Sat/ISIS.git", cache_root, backend)

    assert success.status is EditionStatus.FETCHED
    assert unknown.status is EditionStatus.DENIED
    assert refused.status is EditionStatus.KEPT
    assert refused.reason is FailureReason.AUTHENTICATION
    messages.extend(result_.message for result_ in (success, unknown, refused))
    captured = capfd.readouterr()
    outputs = [*messages, caplog.text, captured.out, captured.err]
    for text_ in outputs:
        assert TOKEN not in text_
        assert WRONG_TOKEN not in text_
    config_text = (
        Path(get_mirror_path(cache_root, "Sat/ISIS")) / ".git" / "config"
    ).read_text(encoding="utf8")
    for text_ in ("[remote", "[credential", "url"):
        assert text_ not in config_text
    for path_ in output_dir.rglob("*"):
        if path_.is_file() and not path_.is_symlink():
            content = path_.read_bytes()
            assert TOKEN.encode() not in content
            assert WRONG_TOKEN.encode() not in content
    monkeypatch.setenv("DEP_TOKEN", TOKEN)
    environment = build_web_network_environment(server.url, "DEP_TOKEN", "")
    assert environment is not None
    dumped = json.dumps(environment)
    assert TOKEN not in dumped
    assert "$DEP_TOKEN" in dumped


def test_210_without_a_token_or_a_server_no_request_is_made(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)
    url = f"{server.url}/grp/Sat/ISIS.git"

    monkeypatch.delenv("DEP_TOKEN")
    absent = _fetch(url, cache_root, _create_backend(cache_root, server.url))
    monkeypatch.setenv("DEP_TOKEN", TOKEN)
    # The invalid name exists in the environment, with a token in it.
    monkeypatch.setenv("A;B", TOKEN)
    invalid_name = _fetch(
        url,
        cache_root,
        WebMirrorBackend(
            GitConfig(gitlab_url=server.url, token_env="A;B"), cache_root
        ),
    )

    for result_ in (absent, invalid_name):
        assert result_.status is EditionStatus.UNAVAILABLE
        assert result_.reason is FailureReason.NO_TOKEN
        assert result_.message == (
            "There is no access token for GitLab: the edition B1 of "
            "SYS-SPEC (dependency SYS) cannot be fetched."
        )
    assert server.seen_credentials == set()
    assert server.unauthenticated_request_count == 0

    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    for git_config_ in (None, GitConfig(gitlab_url="ftp://h")):
        fetch = fetch_web_dependencies(
            str(project_root), str(tmp_path / "other"), git_config_
        )
        assert fetch.results[0].status is EditionStatus.UNAVAILABLE
        assert fetch.results[0].reason is FailureReason.NO_SERVER
    assert server.seen_credentials == set()
    assert server.unauthenticated_request_count == 0


@POSIX_ONLY
def test_211_the_mirror_runs_no_hook_and_takes_no_upstream_configuration(
    tmp_path: Path, upstream: Upstream
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    witnesses = tmp_path / "witnesses"
    witnesses.mkdir()
    hooks_names = (
        "reference-transaction",
        "post-checkout",
        "post-index-change",
    )
    hooks_path = tmp_path / "machine-hooks"
    template_path = tmp_path / "machine-template"
    (template_path / "hooks").mkdir(parents=True)
    hooks_path.mkdir()
    for folder_ in (hooks_path, template_path / "hooks"):
        for name_ in hooks_names:
            _write_script(
                folder_ / name_, f"touch '{witnesses / name_}'\ncat >/dev/null"
            )
    fsmonitor_path = tmp_path / "fsmonitor"
    _write_script(fsmonitor_path, f"touch '{witnesses / 'fsmonitor'}'")
    Path(os.environ["GIT_CONFIG_GLOBAL"]).write_text(
        f"[core]\n\thooksPath = {hooks_path}\n"
        f"[init]\n\ttemplateDir = {template_path}\n",
        encoding="utf8",
    )
    with open(upstream.bare_path / "config", "a", encoding="utf8") as file_:
        file_.write(
            f"[core]\n\tfsmonitor = {fsmonitor_path}\n"
            '[remote "x"]\n\turl = https://example.invalid/x.git\n'
            '[filter "x"]\n\tsmudge = false\n'
        )
    cache_root = _get_cache_root(tmp_path)

    result = _fetch(upstream.file_url, cache_root)

    assert result.status is EditionStatus.FETCHED
    assert list(witnesses.iterdir()) == []
    mirror = Path(get_mirror_path(cache_root, DEPENDENCY.project))
    assert not (mirror / ".git" / "hooks").exists()
    config_text = (mirror / ".git" / "config").read_text(encoding="utf8")
    for text_ in ("fsmonitor", "remote", "filter", "x.git", "smudge"):
        assert text_ not in config_text


@POSIX_ONLY
def test_212_the_extraction_runs_no_filter_and_writes_no_link(
    tmp_path: Path, upstream: Upstream
) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("secret\n", encoding="utf8")
    witness = tmp_path / "filter-witness"
    os.symlink(secret, upstream.work_path / "outside.sdoc")
    first = upstream.commit(
        {
            ".gitattributes": "*.sdoc filter=evil\n",
            "doc.sdoc": "text of the document\n",
        }
    )
    upstream.commit_gitlink("vendor/sub", first)
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    filter_path = tmp_path / "smudge"
    _write_script(filter_path, f"touch '{witness}'\ncat")
    Path(os.environ["GIT_CONFIG_GLOBAL"]).write_text(
        f'[filter "evil"]\n\tsmudge = {filter_path}\n\trequired = true\n',
        encoding="utf8",
    )
    cache_root = _get_cache_root(tmp_path)

    result = _fetch(upstream.file_url, cache_root)

    assert result.status is EditionStatus.FETCHED
    assert result.folder is not None
    folder = Path(result.folder)
    assert not witness.exists()
    assert (folder / "doc.sdoc").read_text(
        encoding="utf8"
    ) == "text of the document\n"
    link = folder / "outside.sdoc"
    assert link.is_file() and not link.is_symlink()
    assert link.read_text(encoding="utf8") == str(secret)
    assert (folder / "vendor" / "sub").is_dir()
    mirror = Path(get_mirror_path(cache_root, DEPENDENCY.project))
    assert not (mirror / ".git" / "modules").exists()


def test_213_two_fetches_at_the_same_time_give_one_tree(
    tmp_path: Path, upstream: Upstream
) -> None:
    commit = upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)
    backend = _create_backend(cache_root)
    barrier = threading.Barrier(2)
    results: List[EditionResult] = []

    def fetch_after_the_barrier() -> None:
        barrier.wait()
        results.append(
            fetch_edition(
                backend,
                DEPENDENCY,
                upstream_url=upstream.file_url,
                cache_root=cache_root,
            )
        )

    threads = [
        threading.Thread(target=fetch_after_the_barrier) for _ in range(2)
    ]
    for thread_ in threads:
        thread_.start()
    for thread_ in threads:
        thread_.join(120)

    assert [result_.status for result_ in results] == [
        EditionStatus.FETCHED,
        EditionStatus.FETCHED,
    ]
    assert results[0].folder == results[1].folder
    assert sorted(os.listdir(get_edition_path(cache_root, DEPENDENCY))) == (
        sorted([CURRENT_FILE_NAME, commit])
    )


def test_214_a_moved_tag_gives_the_new_tree(
    tmp_path: Path, upstream: Upstream
) -> None:
    first = upstream.commit({"doc.sdoc": "first\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)
    before = _fetch(upstream.file_url, cache_root)
    second = upstream.commit({"doc.sdoc": "second\n"})
    upstream.tag("SYS-SPEC/B1", second)
    upstream.push()

    after = _fetch(upstream.file_url, cache_root)

    edition_path = get_edition_path(cache_root, DEPENDENCY)
    assert before.folder == os.path.join(edition_path, first)
    assert after.folder == os.path.join(edition_path, second)
    assert (Path(edition_path) / CURRENT_FILE_NAME).read_text() == second
    assert sorted(os.listdir(edition_path)) == sorted(
        [CURRENT_FILE_NAME, second]
    )
    assert find_edition_folder(cache_root, DEPENDENCY) == after.folder


def test_215_an_edition_too_large_is_not_extracted(
    tmp_path: Path, upstream: Upstream, monkeypatch: pytest.MonkeyPatch
) -> None:
    upstream.commit({"one.sdoc": "one\n", "two.sdoc": "two\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)
    mirror = get_mirror_path(cache_root, DEPENDENCY.project)

    for name_, value_ in (
        ("MAXIMUM_EDITION_FILES", 1),
        ("MAXIMUM_EDITION_BYTES", 5),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(edition_fetch, name_, value_)
            result = _fetch(upstream.file_url, cache_root)

        assert result.status is EditionStatus.TOO_LARGE
        assert result.folder is None
        assert not os.path.exists(get_edition_path(cache_root, DEPENDENCY))
        assert _list_references(mirror) == []

    assert _fetch(upstream.file_url, cache_root).is_available is True


def test_216_the_cache_is_cleaned_after_a_complete_run(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "one\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.commit({"doc.sdoc": "two\n"})
    upstream.tag("SYS-SPEC/B2")
    other = Upstream(tmp_path / "upstream", "grp/Sat/Other")
    other.commit({"doc.sdoc": "other\n"})
    other.tag("OTH-SPEC/A")
    upstream.push()
    other.push()
    first = Dependency("SYS", "Sat/ISIS", "SYS-SPEC", "B1")
    second = Dependency("OTH", "Sat/Other", "OTH-SPEC", "A")
    project_root = _write_dependencies(tmp_path, first, second)
    cache_root = _get_cache_root(tmp_path)
    backend = _create_backend(cache_root, server.url)

    def run() -> DependencyFetch:
        return fetch_dependencies(
            backend,
            str(project_root),
            server_url=server.url,
            projects_root="grp",
            cache_root=cache_root,
        )

    fetch = run()
    assert [result_.status for result_ in fetch.results] == [
        EditionStatus.FETCHED,
        EditionStatus.FETCHED,
    ]
    old_edition = get_edition_path(cache_root, first)
    isis_mirror = get_mirror_path(cache_root, first.project)
    other_mirror = get_mirror_path(cache_root, second.project)
    assert _list_references(isis_mirror) == ["refs/tags/SYS-SPEC/B1"]

    # A new edition: the old folder and the old tag leave.
    changed = DependencyFile((first, second)).set_edition("SYS", "B2")
    save_dependencies(str(project_root), changed)
    run()
    assert not os.path.exists(old_edition)
    assert _list_references(isis_mirror) == ["refs/tags/SYS-SPEC/B2"]

    # A dependency that goes: its mirror goes.
    save_dependencies(str(project_root), changed.without_dependency("OTH"))
    run()
    assert not os.path.exists(other_mirror)
    assert os.path.isdir(isis_mirror)

    # An invalid file: nothing is removed.
    snapshot = _list_tree(Path(cache_root))
    (project_root / DEPENDENCIES_FILE_NAME).write_text("{", encoding="utf8")
    invalid = run()
    assert invalid.results == ()
    assert invalid.cleaned is False
    assert _list_tree(Path(cache_root)) == snapshot

    # No file: the whole cache of the dependencies goes.
    (project_root / DEPENDENCIES_FILE_NAME).unlink()
    absent = run()
    assert absent.cleaned is True
    assert not (Path(cache_root) / "dependencies").exists()


def test_217_the_messages_are_in_french() -> None:
    try:
        i18n.set_language("fr")
        assert EditionResult(DEPENDENCY, EditionStatus.DENIED).message == (
            "Le projet Sat/ISIS est introuvable sur GitLab, ou vous n'y "
            "avez pas accès : la dépendance SYS n'est pas affichée."
        )
        assert EditionResult(DEPENDENCY, EditionStatus.MISSING_TAG).message == (
            "Le projet Sat/ISIS n'a pas d'édition B1 du document "
            "SYS-SPEC : la dépendance SYS n'est pas affichée."
        )
        assert EditionResult(
            DEPENDENCY,
            EditionStatus.KEPT,
            "/somewhere",
            FailureReason.UNREACHABLE,
        ).message == (
            "GitLab ne répond pas : la dépendance SYS montre l'édition B1 "
            "de SYS-SPEC récupérée auparavant."
        )
        i18n.set_language("en")
        assert EditionResult(DEPENDENCY, EditionStatus.DENIED).message == (
            "The project Sat/ISIS cannot be found on GitLab, or you "
            "have no access to it: the dependency SYS is not shown."
        )
    finally:
        i18n.set_language(i18n.DEFAULT_LANGUAGE)


def test_218_the_fetch_modules_import_nothing_of_the_desktop() -> None:
    root = Path(__file__).resolve().parents[5]
    code = (
        "import sys\n"
        "import strictdoc.features.dependencies.edition_fetch\n"
        "import strictdoc.features.dependencies.dependency_file\n"
        "import strictdoc.features.dependencies.locations\n"
        "found = [name for name in sys.modules if "
        "name.startswith('strictdoc.features.desktop') or "
        "name.split('.')[0] == 'platformdirs']\n"
        "print(','.join(sorted(found)))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(root)},
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )

    assert result.stdout.strip() == ""


def test_219_find_edition_folder_reads_only_a_complete_tree(
    tmp_path: Path,
) -> None:
    cache_root = _get_cache_root(tmp_path)
    edition_path = Path(get_edition_path(cache_root, DEPENDENCY))
    commit = "a" * 40
    assert find_edition_folder(cache_root, DEPENDENCY) is None

    edition_path.mkdir(parents=True)
    assert find_edition_folder(cache_root, DEPENDENCY) is None
    current = edition_path / CURRENT_FILE_NAME
    # A name that leads to a folder that exists, out of the edition folder
    # (the edition folder of another dependency, for example).
    sibling = edition_path.parent / ("b" * 24)
    sibling.mkdir()
    for outside_ in (f"../{sibling.name}", "../x"):
        current.write_text(outside_, encoding="utf8")
        assert find_edition_folder(cache_root, DEPENDENCY) is None
    current.write_text(commit, encoding="utf8")
    assert find_edition_folder(cache_root, DEPENDENCY) is None
    current.write_text("a" * 100, encoding="utf8")
    assert find_edition_folder(cache_root, DEPENDENCY) is None

    current.write_text(commit, encoding="utf8")
    (edition_path / commit).mkdir()
    assert find_edition_folder(cache_root, DEPENDENCY) == str(
        edition_path / commit
    )
    assert sorted(os.listdir(edition_path)) == [CURRENT_FILE_NAME, commit]

    if sys.platform != "win32":
        (edition_path / commit).rmdir()
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        os.symlink(elsewhere, edition_path / commit)
        assert find_edition_folder(cache_root, DEPENDENCY) is None
        (edition_path / commit).unlink()
        (edition_path / commit).mkdir()
        current.unlink()
        real_current = tmp_path / "real-current"
        real_current.write_text(commit, encoding="utf8")
        os.symlink(real_current, current)
        assert find_edition_folder(cache_root, DEPENDENCY) is None
        assert stat.S_ISLNK(os.lstat(current).st_mode)


@POSIX_ONLY
def test_220_an_inherited_configuration_parameter_runs_no_hook(
    tmp_path: Path, upstream: Upstream, monkeypatch: pytest.MonkeyPatch
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    witnesses = tmp_path / "witnesses"
    witnesses.mkdir()
    hooks_path = tmp_path / "inherited-hooks"
    hooks_path.mkdir()
    for name_ in ("reference-transaction", "post-checkout"):
        _write_script(
            hooks_path / name_, f"touch '{witnesses / name_}'\ncat >/dev/null"
        )
    # What a Git command that started the server would pass on.
    monkeypatch.setenv(
        "GIT_CONFIG_PARAMETERS", f"'core.hookspath'='{hooks_path}'"
    )

    result = _fetch(upstream.file_url, _get_cache_root(tmp_path))

    assert result.status is EditionStatus.FETCHED
    assert list(witnesses.iterdir()) == []


def test_221_the_fetch_works_where_kill_after_timeout_is_not_available(
    tmp_path: Path, upstream: Upstream, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = upstream.commit({"doc.sdoc": "first\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    original = Git.execute

    def execute(self: Git, command: Any, *args: Any, **kwargs: Any) -> Any:
        # What GitPython does on Windows, before it starts the program.
        if kwargs.get("kill_after_timeout") is not None:
            raise GitCommandError(
                command, '"kill_after_timeout" feature is not supported.'
            )
        return original(self, command, *args, **kwargs)

    monkeypatch.setattr(Git, "execute", execute)
    cache_root = _get_cache_root(tmp_path)

    before = _fetch(upstream.file_url, cache_root)
    second = upstream.commit({"doc.sdoc": "second\n"})
    upstream.tag("SYS-SPEC/B1", second)
    upstream.push()
    after = _fetch(upstream.file_url, cache_root)

    edition_path = get_edition_path(cache_root, DEPENDENCY)
    assert before.status is EditionStatus.FETCHED
    assert before.folder == os.path.join(edition_path, first)
    assert after.status is EditionStatus.FETCHED
    assert after.folder == os.path.join(edition_path, second)


@pytest.mark.parametrize(
    "lock_name", ["shallow.lock", "refs/tags/SYS-SPEC/B1.lock"]
)
def test_222_a_lock_left_in_the_mirror_is_removed_with_the_mirror(
    tmp_path: Path, upstream: Upstream, lock_name: str
) -> None:
    upstream.commit({"doc.sdoc": "first\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)
    assert _fetch(upstream.file_url, cache_root).is_available is True
    mirror = get_mirror_path(cache_root, DEPENDENCY.project)
    # What a fetch that was killed leaves in the mirror.
    lock_path = Path(mirror) / ".git" / lock_name
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text("", encoding="utf8")
    second = upstream.commit({"doc.sdoc": "second\n"})
    upstream.tag("SYS-SPEC/B1", second)
    upstream.push()

    result = _fetch(upstream.file_url, cache_root)

    assert result.status is EditionStatus.FETCHED
    assert result.folder == os.path.join(
        get_edition_path(cache_root, DEPENDENCY), second
    )
    assert not lock_path.exists()
    assert _list_references(mirror) == ["refs/tags/SYS-SPEC/B1"]


@pytest.mark.parametrize(
    "lock_name", ["shallow.lock", "refs/tags/SYS-SPEC/B1.lock"]
)
def test_223_a_lock_that_stays_is_a_local_error_and_not_an_offline_run(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
    lock_name: str,
) -> None:
    upstream.commit({"doc.sdoc": "first\n"})
    upstream.tag("SYS-SPEC/B1")
    other = Upstream(tmp_path / "upstream", "grp/Sat/Other")
    other.commit({"doc.sdoc": "other\n"})
    other.tag("OTH-SPEC/A")
    upstream.push()
    other.push()
    second_dependency = Dependency("TWO", "Sat/Other", "OTH-SPEC", "A")
    project_root = _write_dependencies(tmp_path, DEPENDENCY, second_dependency)
    cache_root = _get_cache_root(tmp_path)
    backend = _create_backend(cache_root, server.url)

    def run(used_backend: MirrorBackend) -> DependencyFetch:
        return fetch_dependencies(
            used_backend,
            str(project_root),
            server_url=server.url,
            projects_root="grp",
            cache_root=cache_root,
        )

    assert run(backend).results[0].status is EditionStatus.FETCHED
    mirror = get_mirror_path(cache_root, DEPENDENCY.project)
    lock_path = Path(mirror) / ".git" / lock_name
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text("", encoding="utf8")
    moved = upstream.commit({"doc.sdoc": "second\n"})
    upstream.tag("SYS-SPEC/B1", moved)
    upstream.push()
    # The mirror cannot be removed: the lock stays after the second try.

    def keep_the_path(path: str) -> None:
        del path

    monkeypatch.setattr(edition_fetch, "_remove_path", keep_the_path)
    spy = _SpyBackend(backend)

    fetch = run(spy)

    assert fetch.results[0].status is EditionStatus.KEPT
    assert fetch.results[0].reason is FailureReason.LOCAL_ERROR
    assert fetch.results[0].message == (
        "The cache of the dependency SYS cannot be updated: it shows the "
        "edition B1 of SYS-SPEC fetched before."
    )
    assert fetch.results[1].status is EditionStatus.FETCHED
    # Two for the first dependency (the try and the second try), and one for
    # the next one: it is not offline.
    assert spy.network_call_count == 3


def test_224_a_late_cleaning_keeps_what_a_later_fetch_wrote(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upstream.commit({"doc.sdoc": "one\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.commit({"doc.sdoc": "two\n"})
    upstream.tag("SYS-SPEC/B2")
    upstream.push()
    newer = Dependency("SYS", "Sat/ISIS", "SYS-SPEC", "B2")
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    cache_root = _get_cache_root(tmp_path)
    backend = _create_backend(cache_root, server.url)
    original_fetch_edition = edition_fetch.fetch_edition
    original_fetch_dependencies = edition_fetch.fetch_dependencies
    started: List[bool] = []

    def run() -> DependencyFetch:
        return original_fetch_dependencies(
            backend,
            str(project_root),
            server_url=server.url,
            projects_root="grp",
            cache_root=cache_root,
        )

    def fetch_then_let_another_run_end(
        *args: Any, **kwargs: Any
    ) -> EditionResult:
        result = original_fetch_edition(*args, **kwargs)
        if len(started) == 0:
            # The file changes and a whole run ends before this one cleans.
            started.append(True)
            save_dependencies(str(project_root), DependencyFile((newer,)))
            run()
        return result

    monkeypatch.setattr(
        edition_fetch, "fetch_edition", fetch_then_let_another_run_end
    )

    fetch = run()

    assert fetch.results[0].status is EditionStatus.FETCHED
    assert fetch.cleaned is True
    folder = find_edition_folder(cache_root, newer)
    assert folder is not None
    assert (Path(folder) / "doc.sdoc").read_text(encoding="utf8") == "two\n"
    mirror = get_mirror_path(cache_root, newer.project)
    assert _list_references(mirror) == ["refs/tags/SYS-SPEC/B2"]
    assert not os.path.exists(get_edition_path(cache_root, DEPENDENCY))


@pytest.mark.parametrize(
    "lock_name", ["shallow.lock", "refs/tags/SYS-SPEC/B1.lock"]
)
def test_225_a_lock_in_the_mirror_does_not_explain_a_failed_ls_remote(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer, lock_name: str
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)
    url = f"{server.url}/grp/Sat/ISIS.git"
    backend = _create_backend(cache_root, server.url)
    assert _fetch(url, cache_root, backend).status is EditionStatus.FETCHED
    mirror = get_mirror_path(cache_root, DEPENDENCY.project)
    lock_path = Path(mirror) / ".git" / lock_name
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text("", encoding="utf8")
    # The extraction is gone and the server is: the mirror is the only copy.
    shutil.rmtree(get_edition_path(cache_root, DEPENDENCY))
    server.stop()

    result = _fetch(url, cache_root, backend)

    # "ls-remote" fails for the network, not for the lock: the mirror is kept
    # and gives the edition without the server.
    assert result.status is EditionStatus.KEPT
    assert result.reason is FailureReason.UNREACHABLE
    assert result.folder is not None
    assert (Path(result.folder) / "doc.sdoc").is_file()
    assert lock_path.exists()


@POSIX_ONLY
def test_226_the_search_for_a_lock_follows_no_link(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.lock").write_text("", encoding="utf8")
    mirror = tmp_path / "mirror"
    git_folder = mirror / ".git"
    (git_folder / "refs").mkdir(parents=True)
    assert edition_fetch._has_lock_file(str(mirror)) is False

    os.symlink(outside, git_folder / "refs" / "link")
    assert edition_fetch._has_lock_file(str(mirror)) is False

    (git_folder / "refs" / "heads.lock").write_text("", encoding="utf8")
    assert edition_fetch._has_lock_file(str(mirror)) is True

    # A ".git" that is a link is no mirror of this application.
    other = tmp_path / "other"
    other.mkdir()
    os.symlink(outside, other / ".git")
    assert edition_fetch._has_lock_file(str(other)) is False
    assert edition_fetch._has_lock_file(str(tmp_path / "absent")) is False


def test_227_a_lock_left_by_an_extraction_is_removed_with_no_new_mirror(
    tmp_path: Path, upstream: Upstream
) -> None:
    upstream.commit({"doc.sdoc": "first\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    cache_root = _get_cache_root(tmp_path)
    assert _fetch(upstream.file_url, cache_root).is_available is True
    mirror = Path(get_mirror_path(cache_root, DEPENDENCY.project))
    witness = mirror / ".git" / "witness"
    witness.write_text("the mirror of before", encoding="utf8")
    second = upstream.commit({"doc.sdoc": "second\n"})
    upstream.tag("SYS-SPEC/B1", second)
    upstream.push()
    # What an extraction that was killed leaves: its temporary index is
    # locked.
    edition_path = Path(get_edition_path(cache_root, DEPENDENCY))
    lock_path = edition_path / f"{second}.index.lock"
    lock_path.write_text("", encoding="utf8")

    result = _fetch(upstream.file_url, cache_root)

    assert result.status is EditionStatus.FETCHED
    assert result.folder == str(edition_path / second)
    assert not lock_path.exists()
    # The mirror is not the cause: it is not made again.
    assert witness.is_file()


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


def _create_backend(
    cache_root: str, gitlab_url: str = "https://gitlab.example.org"
) -> WebMirrorBackend:
    return WebMirrorBackend(
        GitConfig(gitlab_url=gitlab_url, token_env="DEP_TOKEN"), cache_root
    )


def _fetch(
    upstream_url: str,
    cache_root: str,
    backend: Optional[MirrorBackend] = None,
    dependency: Dependency = DEPENDENCY,
) -> EditionResult:
    return fetch_edition(
        backend if backend is not None else _create_backend(cache_root),
        dependency,
        upstream_url=upstream_url,
        cache_root=cache_root,
    )


def _write_dependencies(base: Path, *dependencies: Dependency) -> Path:
    project_root = base / "project"
    project_root.mkdir(exist_ok=True)
    save_dependencies(str(project_root), DependencyFile(tuple(dependencies)))
    return project_root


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


def _write_script(path: Path, body: str) -> None:
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf8")
    path.chmod(0o755)
