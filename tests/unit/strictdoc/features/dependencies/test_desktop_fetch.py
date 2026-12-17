import logging
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple

import pytest

from strictdoc.features.dependencies.dependency_file import (
    Dependency,
    DependencyFile,
    save_dependencies,
)
from strictdoc.features.dependencies.desktop_fetch import (
    fetch_desktop_dependencies,
)
from strictdoc.features.dependencies.edition_fetch import (
    EditionStatus,
    FailureReason,
)
from strictdoc.features.dependencies.locations import (
    find_edition_folder,
    get_dependency_cache_root,
    get_edition_path,
    get_mirror_path,
)
from strictdoc.features.desktop.git_access import (
    DesktopGitService,
    GitAccess,
)
from strictdoc.features.desktop.paths import get_project_output_dir
from strictdoc.features.desktop.settings import DesktopSettings
from tests.unit.strictdoc.features.dependencies.conftest import (
    TOKEN,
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


def test_301_the_desktop_uses_write_version_tree_and_the_session_token(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    calls: List[Tuple[str, str, Path]] = []
    original = DesktopGitService.write_version_tree

    def spy(
        self: DesktopGitService, path: str, tag: str, cache_folder: Path
    ) -> str:
        calls.append((path, tag, cache_folder))
        return original(self, path, tag, cache_folder)

    monkeypatch.setattr(DesktopGitService, "write_version_tree", spy)
    cache_root = str(tmp_path / "cache")

    fetch = fetch_desktop_dependencies(
        _write_dependencies(tmp_path, DEPENDENCY),
        _create_access(tmp_path, server.url),
        DesktopSettings(gitlab_url=server.url, gitlab_projects_root="grp"),
        cache_root=cache_root,
    )

    assert [result_.status for result_ in fetch.results] == [
        EditionStatus.FETCHED
    ]
    assert server.seen_credentials == {f"oauth2:{TOKEN}"}
    assert calls == [
        (
            get_mirror_path(cache_root, DEPENDENCY.project),
            "SYS-SPEC/B1",
            Path(get_edition_path(cache_root, DEPENDENCY)),
        )
    ]
    assert (
        find_edition_folder(cache_root, DEPENDENCY) == fetch.results[0].folder
    )


def test_302_another_server_than_the_session_gets_no_token(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()

    fetch = fetch_desktop_dependencies(
        _write_dependencies(tmp_path, DEPENDENCY),
        _create_access(tmp_path, "https://gitlab.example.org"),
        DesktopSettings(gitlab_url=server.url, gitlab_projects_root="grp"),
        cache_root=str(tmp_path / "cache"),
    )

    assert server.seen_credentials == set()
    assert fetch.results[0].status is EditionStatus.UNAVAILABLE
    assert fetch.results[0].reason is FailureReason.AUTHENTICATION


def test_303_without_a_session_the_last_edition_is_kept_and_nothing_is_sent(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    token: List[Optional[str]] = [TOKEN]
    project_root = _write_dependencies(tmp_path, DEPENDENCY)
    git_access = _create_access(tmp_path, server.url, token)
    settings = DesktopSettings(
        gitlab_url=server.url, gitlab_projects_root="grp"
    )
    cache_root = str(tmp_path / "cache")
    first = fetch_desktop_dependencies(
        project_root, git_access, settings, cache_root=cache_root
    )
    assert first.results[0].status is EditionStatus.FETCHED
    authenticated = set(server.seen_credentials)
    unauthenticated = server.unauthenticated_request_count

    token[0] = None
    second = fetch_desktop_dependencies(
        project_root, git_access, settings, cache_root=cache_root
    )

    assert second.results[0].status is EditionStatus.KEPT
    assert second.results[0].reason is FailureReason.NO_TOKEN
    assert second.results[0].folder == first.results[0].folder
    assert server.seen_credentials == authenticated
    assert server.unauthenticated_request_count == unauthenticated


def test_304_the_token_is_in_no_output_log_configuration_or_file(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    gone = Dependency("GONE", "Sat/Gone", "SYS-SPEC", "B1")
    cache_root = tmp_path / "cache"
    profile = tmp_path / "profile"

    fetch = fetch_desktop_dependencies(
        _write_dependencies(tmp_path, DEPENDENCY, gone),
        _create_access(tmp_path, server.url),
        DesktopSettings(gitlab_url=server.url, gitlab_projects_root="grp"),
        cache_root=str(cache_root),
    )

    # In the order of the aliases of the file.
    assert [result_.status for result_ in fetch.results] == [
        EditionStatus.DENIED,
        EditionStatus.FETCHED,
    ]
    captured = capfd.readouterr()
    outputs = [
        *(result_.message for result_ in fetch.results),
        caplog.text,
        captured.out,
        captured.err,
    ]
    for text_ in outputs:
        assert TOKEN not in text_
    mirror_config = (
        Path(get_mirror_path(str(cache_root), DEPENDENCY.project))
        / ".git"
        / "config"
    ).read_text(encoding="utf8")
    assert TOKEN not in mirror_config
    assert "[remote" not in mirror_config
    assert "[credential" not in mirror_config
    for folder_ in (cache_root, profile):
        for path_ in folder_.rglob("*"):
            if path_.is_file() and not path_.is_symlink():
                assert TOKEN.encode() not in path_.read_bytes()


def test_305_the_desktop_cache_is_in_the_output_cache_of_the_project(
    tmp_path: Path, upstream: Upstream, server: GitHttpServer
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    project_root = _write_dependencies(tmp_path, DEPENDENCY)

    fetch = fetch_desktop_dependencies(
        project_root,
        _create_access(tmp_path, server.url),
        DesktopSettings(gitlab_url=server.url, gitlab_projects_root="grp"),
    )

    cache_root = get_dependency_cache_root(
        str(get_project_output_dir(project_root))
    )
    assert fetch.results[0].status is EditionStatus.FETCHED
    assert (
        find_edition_folder(cache_root, DEPENDENCY) == fetch.results[0].folder
    )
    assert Path(cache_root).is_relative_to(os.environ["XDG_CACHE_HOME"])


@POSIX_ONLY
def test_306_the_desktop_mirror_runs_no_hook_or_filter_and_writes_no_link(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("secret\n", encoding="utf8")
    os.symlink(secret, upstream.work_path / "outside.sdoc")
    upstream.commit(
        {
            ".gitattributes": "*.sdoc filter=evil\n",
            "doc.sdoc": "text of the document\n",
        }
    )
    upstream.tag("SYS-SPEC/B1")
    upstream.push()
    witnesses = tmp_path / "witnesses"
    witnesses.mkdir()
    hooks_path = tmp_path / "system-hooks"
    hooks_path.mkdir()
    for name_ in ("reference-transaction", "post-checkout"):
        _write_script(
            hooks_path / name_, f"touch '{witnesses / name_}'\ncat >/dev/null"
        )
    filter_path = tmp_path / "smudge"
    _write_script(filter_path, f"touch '{witnesses / 'filter'}'\ncat")
    system_configuration = tmp_path / "system-gitconfig"
    system_configuration.write_text(
        f"[core]\n\thooksPath = {hooks_path}\n"
        f'[filter "evil"]\n\tsmudge = {filter_path}\n\trequired = true\n',
        encoding="utf8",
    )
    # The configuration of the system is the one of a computer of the user.
    monkeypatch.delenv("GIT_CONFIG_NOSYSTEM")
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(system_configuration))

    fetch = fetch_desktop_dependencies(
        _write_dependencies(tmp_path, DEPENDENCY),
        _create_access(tmp_path, server.url),
        DesktopSettings(gitlab_url=server.url, gitlab_projects_root="grp"),
        cache_root=str(tmp_path / "cache"),
    )

    assert fetch.results[0].status is EditionStatus.FETCHED
    assert list(witnesses.iterdir()) == []
    folder = fetch.results[0].folder
    assert folder is not None
    assert (Path(folder) / "doc.sdoc").read_text(
        encoding="utf8"
    ) == "text of the document\n"
    link = Path(folder) / "outside.sdoc"
    assert link.is_file() and not link.is_symlink()
    assert link.read_text(encoding="utf8") == str(secret)


def test_307_the_desktop_token_does_not_follow_a_redirection(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    redirect_server: RedirectServer,
) -> None:
    upstream.commit({"doc.sdoc": "text\n"})
    upstream.tag("SYS-SPEC/B1")
    upstream.push()

    fetch = fetch_desktop_dependencies(
        _write_dependencies(tmp_path, DEPENDENCY),
        _create_access(tmp_path, redirect_server.url),
        DesktopSettings(
            gitlab_url=redirect_server.url, gitlab_projects_root="grp"
        ),
        cache_root=str(tmp_path / "cache"),
    )

    assert redirect_server.request_count > 0
    assert server.unauthenticated_request_count > 0
    assert server.seen_credentials == set()
    assert fetch.results[0].status is EditionStatus.UNAVAILABLE
    assert fetch.results[0].reason is FailureReason.AUTHENTICATION


@POSIX_ONLY
def test_308_an_inherited_configuration_parameter_runs_no_hook_on_the_desktop(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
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
    monkeypatch.setenv(
        "GIT_CONFIG_PARAMETERS", f"'core.hookspath'='{hooks_path}'"
    )

    fetch = fetch_desktop_dependencies(
        _write_dependencies(tmp_path, DEPENDENCY),
        _create_access(tmp_path, server.url),
        DesktopSettings(gitlab_url=server.url, gitlab_projects_root="grp"),
        cache_root=str(tmp_path / "cache"),
    )

    assert fetch.results[0].status is EditionStatus.FETCHED
    assert list(witnesses.iterdir()) == []


def _create_access(
    base: Path,
    gitlab_url: str,
    token: Optional[List[Optional[str]]] = None,
) -> GitAccess:
    holder = token if token is not None else [TOKEN]
    return GitAccess(
        get_gitlab_url=lambda: gitlab_url,
        get_access_token=lambda: holder[0],
        profile_directory=base / "profile",
    )


def _write_dependencies(base: Path, *dependencies: Dependency) -> str:
    project_root = base / "project"
    project_root.mkdir(exist_ok=True)
    save_dependencies(str(project_root), DependencyFile(tuple(dependencies)))
    return str(project_root)


def _write_script(path: Path, body: str) -> None:
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf8")
    path.chmod(0o755)
