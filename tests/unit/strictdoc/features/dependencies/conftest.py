"""
The tests of the dependencies never touch the folders of the user, and never
read the Git setup of the computer: the home folder, the folders of the
configuration and of the cache, and the global configuration of Git are in
the folder of the test.
"""

import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, Iterator, Optional

import pytest

from strictdoc.features.i18n.languages import DEFAULT_LANGUAGE, set_language
from tests.unit.strictdoc.features.desktop.git_http_server import (
    GitHttpServer,
)

# Tokens that the tests make up.
TOKEN = "made-up-token-of-the-tests"
WRONG_TOKEN = "made-up-token-that-the-server-refuses"
IDENTITY = {
    "GIT_AUTHOR_NAME": "Test Author",
    "GIT_AUTHOR_EMAIL": "author@example.org",
    "GIT_COMMITTER_NAME": "Test Author",
    "GIT_COMMITTER_EMAIL": "author@example.org",
}


class Upstream:
    """
    The repository of a project on a server: a bare repository and a working
    clone that makes the commits, the tags and the branches. The bare
    repositories are in served_path. Nothing reaches the bare repository
    before push() (and delete_tag and ref, which write in it).
    """

    def __init__(self, root: Path, project: str) -> None:
        self.served_path: Path = root / "served"
        self.bare_path: Path = self.served_path / f"{project}.git"
        self.work_path: Path = root / "work" / project
        self.bare_path.parent.mkdir(parents=True, exist_ok=True)
        self.work_path.mkdir(parents=True)
        _run_git(self.bare_path.parent, "init", "--bare", str(self.bare_path))
        _run_git(self.work_path, "init", "--quiet")
        _run_git(self.work_path, "remote", "add", "origin", str(self.bare_path))

    @property
    def file_url(self) -> str:
        return self.bare_path.as_uri()

    def commit(self, files: Dict[str, str], message: str = "A commit.") -> str:
        """Write the files, commit them and give the commit."""
        for name_, text_ in files.items():
            path = self.work_path / name_
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text_, encoding="utf8")
        _run_git(self.work_path, "add", "--all")
        _run_git(self.work_path, "commit", "--quiet", "-m", message)
        return _run_git(self.work_path, "rev-parse", "HEAD")

    def commit_gitlink(self, path: str, target: str) -> str:
        """Commit an entry of a submodule that points at a commit."""
        _run_git(
            self.work_path,
            "update-index",
            "--add",
            "--cacheinfo",
            f"160000,{target},{path}",
        )
        _run_git(self.work_path, "commit", "--quiet", "-m", "A submodule.")
        return _run_git(self.work_path, "rev-parse", "HEAD")

    def tag(self, name: str, commit: Optional[str] = None) -> None:
        """An annotated tag, on the last commit unless one is given."""
        _run_git(
            self.work_path,
            "tag",
            "--force",
            "-a",
            "-m",
            name,
            name,
            commit if commit is not None else "HEAD",
        )

    def branch(self, name: str, commit: Optional[str] = None) -> None:
        _run_git(
            self.work_path,
            "branch",
            "--force",
            name,
            commit if commit is not None else "HEAD",
        )

    def ref(self, full_name: str, commit: Optional[str] = None) -> None:
        """Make a reference of any name in the bare repository."""
        _run_git(
            self.work_path,
            "push",
            "--force",
            "--quiet",
            "origin",
            f"{commit if commit is not None else 'HEAD'}:{full_name}",
        )

    def delete_tag(self, name: str) -> None:
        _run_git(self.bare_path, "tag", "--delete", name)
        _run_git(self.work_path, "tag", "--delete", name)

    def push(self) -> None:
        """Send every branch and every tag, over the ones that are there."""
        _run_git(
            self.work_path,
            "push",
            "--force",
            "--quiet",
            "origin",
            "refs/heads/*:refs/heads/*",
            "refs/tags/*:refs/tags/*",
        )


class RedirectServer:
    """
    A server on the loopback address that answers every request with a
    redirection to the same path on another server: another origin, as far as
    Git is concerned. request_count tells how many requests it got.
    """

    def __init__(self, target_url: str) -> None:
        self.request_count: int = 0
        self._target_url: str = target_url
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def url(self) -> str:
        assert self._server is not None
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def start(self) -> None:
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                owner.request_count += 1
                self.send_response(302)
                self.send_header("Location", f"{owner._target_url}{self.path}")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(
                self,
                format: str,  # noqa: A002
                *args: object,
            ) -> None:
                del format, args

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(5)
            self._thread = None


@pytest.fixture(autouse=True)
def isolate_the_computer(
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    machine = tmp_path_factory.mktemp("machine")
    home = machine / "home"
    home.mkdir()
    git_configuration = home / ".gitconfig"
    git_configuration.write_text("")
    folders = {
        "HOME": home,
        "USERPROFILE": home,
        "XDG_CONFIG_HOME": machine / "config",
        "XDG_CACHE_HOME": machine / "cache",
        "XDG_DATA_HOME": machine / "data",
        "XDG_STATE_HOME": machine / "state",
        "APPDATA": machine / "config",
        "LOCALAPPDATA": machine / "data",
    }
    for name_, folder_ in folders.items():
        folder_.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name_, str(folder_))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(git_configuration))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for name_ in (
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_PARAMETERS",
        "GIT_ASKPASS",
        "SSH_ASKPASS",
        "GIT_ALLOW_PROTOCOL",
        "STRICTDOC_DESKTOP_GIT_TOKEN",
        "DEP_TOKEN",
    ):
        monkeypatch.delenv(name_, raising=False)
    yield
    set_language(DEFAULT_LANGUAGE)


@pytest.fixture(name="upstream")
def fixture_upstream(tmp_path: Path) -> Upstream:
    """
    The repository of the project Sat/ISIS under the root "grp", in a folder
    of the test: a server of that folder gives it at grp/Sat/ISIS.git.
    """
    return Upstream(tmp_path / "upstream", "grp/Sat/ISIS")


@pytest.fixture(name="server")
def fixture_server(upstream: Upstream) -> Iterator[GitHttpServer]:
    """A Git server on the loopback address that gives the repositories."""
    server = GitHttpServer(upstream.served_path, "oauth2", TOKEN)
    server.start()
    yield server
    server.stop()


@pytest.fixture(name="redirect_server")
def fixture_redirect_server(server: GitHttpServer) -> Iterator[RedirectServer]:
    """A server on the loopback address that sends everything to "server"."""
    redirect_server = RedirectServer(server.url)
    redirect_server.start()
    yield redirect_server
    redirect_server.stop()


def _run_git(folder: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments],
        cwd=folder,
        env={**os.environ, **IDENTITY},
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return result.stdout.strip()
