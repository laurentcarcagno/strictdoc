"""
The folder of a project on the disk: the check of a chosen folder and the
clone of the project into it.

The clone and the update run Git with the environment of git_access.py: the
token of the signed-in user for the GitLab of the session, no other credential
and no question to the user.

The clone and the update bring the submodules of the project too, at every
level. A submodule must be on the same server as the project: the application
sends the token of the session to that server only. A submodule whose address
leads to another server is left out with a warning, before anything is taken
from the network. An address of SSH on the same host as the project is brought
over HTTPS, with the same token. A submodule that cannot be brought is left out
too: it never cancels a clone and never replaces the result of an update.
"""

import logging
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
from contextlib import nullcontext
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlsplit

# GitPython refuses to be imported when the git program is missing, which
# would stop the whole application. With "quiet" only the use of Git fails.
os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")

from git import Git, Repo  # noqa: E402
from git.exc import (  # noqa: E402
    GitCommandError,
    GitError,
    InvalidGitRepositoryError,
)

from strictdoc.features.desktop.bundled_tools import (  # noqa: E402
    get_hidden_window_flags,
)
from strictdoc.features.desktop.git_access import (  # noqa: E402
    GitAccess,
    UnsafeRepositoryError,
    check_repository_for_network,
    has_credentials_in_url,
)
from strictdoc.features.desktop.project_gate import ProjectGate  # noqa: E402
from strictdoc.features.desktop.project_runtime import (  # noqa: E402
    Inhibition,
    ProjectRuntime,
)
from strictdoc.features.i18n.i18n import gettext  # noqa: E402

logger = logging.getLogger(__name__)

REMOTE_NAME = "origin"

# A path of more than about 260 characters fails on Windows, and the project
# adds its own sub-folders to the folder that the user chooses.
WINDOWS_MAX_FOLDER_PATH_LENGTH = 200

# "git pull" is stopped after this time, for example on a network that drops.
PULL_TIMEOUT_SECONDS = 30.0

_SCP_LIKE_URL = re.compile(r"^[^@/:]+@([^:/]+):(?!//)(.+)$")

# GitLab finds a project path without the case on these schemes.
_CASE_FREE_SCHEMES = frozenset({"http", "https", "ssh"})
_DEFAULT_PORTS = {"http": 80, "https": 443, "ssh": 22}


class FolderStatus(Enum):
    # An empty folder: the project is cloned into it.
    EMPTY = "empty"
    # A clone of this project: the application uses it as it is.
    SAME_REPOSITORY = "same_repository"
    REFUSED = "refused"


class AddressMatch(Enum):
    # The same scheme, host, port and path: the same project, as it was
    # received.
    SAME = "same"
    # The same host and path by another scheme or port, SSH for a project that
    # the catalog gives by HTTPS.
    OTHER_ADDRESS = "other_address"
    OTHER_PROJECT = "other_project"


@dataclass(frozen=True)
class FolderCheck:
    status: FolderStatus
    # The reason of a refusal, for the user.
    reason: str = ""


class WorkspaceError(Exception):
    """A failure that the user can read, for example a failed clone."""


class UpdateDeferredError(WorkspaceError):
    """
    The update has things to bring and a page has an editor open: the files
    of the working copy do not change under the typing. The update applies when
    the last editor is closed.
    """


class SubmoduleRefusedError(WorkspaceError):
    """
    The address of a part is on another server than the project. Nothing was
    taken from the network for it. The message is complete and ready to show.
    """


@dataclass
class SubmoduleReport:
    """
    What the update of the submodules did. "changed_paths" holds the absolute
    paths of the submodules whose commit changed. "warnings" holds one sentence
    for each part that was left out or not brought, ready to show: the update
    goes on without it and tries the part again at the next update.
    """

    changed_paths: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def normalize_clone_url(url: str) -> str:
    """
    A form of a repository URL that two spellings of one repository share: the
    scheme and the host in lower case, no user name or password, no port that
    is the default of the scheme, no final slash and no final ".git". The
    address "git@host:group/project.git" of SSH is the same as
    "ssh://host/group/project".
    """
    text = url.strip()
    scp_match = _SCP_LIKE_URL.match(text)
    if scp_match is not None:
        text = f"ssh://{scp_match.group(1)}/{scp_match.group(2)}"
    elif text.startswith("/"):
        text = f"file://{text}"
    parts = urlsplit(text)
    host = parts.hostname.lower() if parts.hostname is not None else ""
    scheme = parts.scheme.lower()
    if parts.port is not None and _DEFAULT_PORTS.get(scheme) != parts.port:
        host = f"{host}:{parts.port}"
    path = parts.path.rstrip("/")
    if path.endswith(".git"):
        path = path[: -len(".git")].rstrip("/")
    return f"{scheme}://{host}{path}"


def match_project_address(origin_url: str, clone_url: str) -> AddressMatch:
    """
    Compare the address of the clone of a folder with the address of the
    project in the catalog. Both go through normalize_clone_url first. The
    path of an address of HTTP, HTTPS or SSH is compared without the case, as
    GitLab finds a path. The path of a folder of the disk ("file://") is
    compared as it is.

    SAME is the same scheme, host, port and path. OTHER_ADDRESS is the same
    host and path by another scheme or port: the clone leads to the same
    project, but the sending of the commits goes to the address of the
    session only. Anything else is OTHER_PROJECT.
    """
    origin_parts = urlsplit(normalize_clone_url(origin_url))
    expected_parts = urlsplit(normalize_clone_url(clone_url))
    is_path_free_of_case = (
        origin_parts.scheme in _CASE_FREE_SCHEMES
        and expected_parts.scheme in _CASE_FREE_SCHEMES
    )
    origin_path = origin_parts.path
    expected_path = expected_parts.path
    if is_path_free_of_case:
        origin_path = origin_path.casefold()
        expected_path = expected_path.casefold()
    if origin_path != expected_path:
        return AddressMatch.OTHER_PROJECT
    if (
        origin_parts.scheme == expected_parts.scheme
        and origin_parts.netloc == expected_parts.netloc
    ):
        return AddressMatch.SAME
    if (
        is_path_free_of_case
        and origin_parts.hostname == expected_parts.hostname
    ):
        return AddressMatch.OTHER_ADDRESS
    return AddressMatch.OTHER_PROJECT


def check_folder(
    folder: str,
    clone_url: str,
    *,
    max_path_length: Optional[int] = None,
) -> FolderCheck:
    """
    Tell what the application does with a folder that the user chose for the
    project whose repository has this URL.

    On Windows, a folder whose path is longer than the limit is refused. The
    argument sets another limit (the tests), or none.
    """
    return _check_folder(
        folder,
        clone_url,
        max_path_length=max_path_length,
        is_clone_required=False,
    )


def check_existing_clone(
    folder: str,
    clone_url: str,
    *,
    max_path_length: Optional[int] = None,
) -> FolderCheck:
    """
    Tell whether a folder holds a clone of the project whose repository has
    this URL, for a project that changes its folder. It is the check of
    check_folder, except that an empty folder is refused (the folder must
    already hold a copy) and that a folder with no clone says so.
    """
    return _check_folder(
        folder,
        clone_url,
        max_path_length=max_path_length,
        is_clone_required=True,
    )


def clone_project(
    clone_url: str, folder: str, *, git_access: Optional[GitAccess] = None
) -> List[str]:
    """
    Clone the repository into an empty folder, with its submodules at every
    level. It returns the warnings about the submodules that were left out:
    a part on another server than the project, or a part that could not be
    brought. The project stays and the other parts come. The next update tries
    the parts again. An address of SSH on the same host as the project is
    brought over HTTPS.

    The function checks the folder itself, just before the clone: a folder
    with anything in it is left untouched and raises a WorkspaceError. A
    failed clone of the project leaves the folder as it was before: an empty
    folder is emptied again and a folder that did not exist is removed, so
    that the user can retry with the same folder. The error has a message to
    show. Git never asks for a password and never uses a credential of the
    computer: it has the token of the signed-in user, for the GitLab of the
    session only, or none. Without a credential, the clone of a private
    project fails.
    """
    if clone_url.strip().startswith("-"):
        raise WorkspaceError(_get_clone_failed_message("invalid URL"))
    if has_credentials_in_url(clone_url):
        # Nothing but the token of the session goes to a server.
        raise WorkspaceError(
            _get_clone_failed_message(
                gettext(
                    "The address of the project holds a user name or a "
                    "password."
                )
            )
        )
    full_path = os.path.abspath(folder)
    if os.path.lexists(full_path) and (
        not os.path.isdir(full_path) or len(os.listdir(full_path)) > 0
    ):
        raise WorkspaceError(
            gettext(
                "The folder %(folder)s is not empty and does not hold this "
                "project. Choose an empty folder."
            )
            % {"folder": full_path}
        )
    was_folder_present = os.path.isdir(full_path)
    try:
        return _clone(
            clone_url,
            folder,
            git_access if git_access is not None else GitAccess(),
        )
    except (GitError, OSError, ValueError) as exception_:
        restore_folder(full_path, was_folder_present)
        raise WorkspaceError(
            _get_clone_failed_message(_get_error_summary(exception_))
        ) from exception_


def fetch_project(
    folder: str,
    *,
    timeout_seconds: float = PULL_TIMEOUT_SECONDS,
    git_access: Optional[GitAccess] = None,
) -> None:
    """
    Bring what the server has into the repository, and change no file of the
    working copy. It takes no exclusion: the network is slow, and the user
    saves meanwhile. Git never asks for a password, it has the token of the
    signed-in user for the server of the session only (or no credential), and
    it is stopped after the timeout, on every platform. It raises
    WorkspaceError when it cannot be done: no server, no network.
    """
    try:
        repo = Repo(folder)
    except (GitError, OSError) as exception_:
        raise WorkspaceError(_get_error_summary(exception_)) from exception_
    is_timed_out = threading.Event()
    try:
        access = git_access if git_access is not None else GitAccess()
        environment = access.build_environment()
        check_repository_for_network(folder, environment)
        repo.git.update_environment(**environment)
        _fetch(repo, timeout_seconds, is_timed_out)
    except UnsafeRepositoryError as exception_:
        raise WorkspaceError(str(exception_)) from exception_
    except (GitError, OSError, ValueError) as exception_:
        if is_timed_out.is_set():
            raise WorkspaceError(
                f"The update stopped after {int(timeout_seconds)} seconds."
            ) from exception_
        raise WorkspaceError(_get_error_summary(exception_)) from exception_
    finally:
        repo.close()


def pull_project(
    folder: str,
    *,
    timeout_seconds: float = PULL_TIMEOUT_SECONDS,
    git_access: Optional[GitAccess] = None,
    gate: Optional[ProjectGate] = None,
    runtime: Optional[ProjectRuntime] = None,
) -> bool:
    """
    Bring the project up to date from its remote, in the way of a
    fast-forward only: a fetch, then a merge that is a fast-forward or
    nothing.

    It returns True when the update changed files and False when there was
    nothing to change. It raises WorkspaceError when Git cannot do it: no
    remote, no network, a branch that has its own commits, a change that
    would be overwritten. In all these cases Git leaves the files as they
    were. Git never asks for a password, it has the token of the signed-in
    user for the GitLab of the session only (or no credential), and it is
    stopped after the timeout, on every platform.

    With the gate of the project, the fetch runs outside of it (the network is
    slow) and the change of the files holds it: a save and the update never
    cross.

    With the runtime of the project, the update does not change the files
    while a page has an editor open: the fetch is done, and the function
    raises UpdateDeferredError (the caller applies the update when the editors
    are closed). When the files change, the server of the project is told in
    the same time, with the gate held: the index is built again before any
    save passes.
    """
    try:
        repo = Repo(folder)
    except (GitError, OSError) as exception_:
        raise WorkspaceError(_get_error_summary(exception_)) from exception_
    is_timed_out = threading.Event()
    try:
        access = git_access if git_access is not None else GitAccess()
        environment = access.build_environment()
        check_repository_for_network(folder, environment)
        repo.git.update_environment(**environment)
        _fetch(repo, timeout_seconds, is_timed_out)
        with gate.hold() if gate is not None else nullcontext():
            head_before = (
                repo.head.commit.hexsha if repo.head.is_valid() else None
            )
            # The merge is local: it needs no token.
            repo.git.update_environment(
                **access.build_environment(is_network=False)
            )
            if runtime is not None and runtime.leases.is_editing():
                if _has_update_to_apply(repo):
                    raise UpdateDeferredError(
                        "The update waits for the end of the typing."
                    )
                return False
            # The watcher is told before Git writes the files: it looks at a
            # change 0.3 seconds after it, and a slow Git must not be seen
            # first.
            incoming = (
                _list_changed_paths(repo, "HEAD", "@{upstream}")
                if runtime is not None and head_before is not None
                else []
            )
            inhibition = (
                runtime.inhibit_paths(incoming)
                if runtime is not None
                else Inhibition()
            )
            try:
                repo.git.merge("--ff-only", "@{upstream}")
            except BaseException:
                if runtime is not None:
                    runtime.release_inhibition(inhibition)
                raise
            head_after = (
                repo.head.commit.hexsha if repo.head.is_valid() else None
            )
            if runtime is not None and head_before != head_after:
                runtime.apply_update(
                    _list_changed_paths(repo, head_before, head_after),
                    inhibition=inhibition,
                )
            elif runtime is not None:
                runtime.release_inhibition(inhibition)
        return head_before != head_after
    except UpdateDeferredError:
        raise
    except UnsafeRepositoryError as exception_:
        raise WorkspaceError(str(exception_)) from exception_
    except (GitError, OSError, ValueError) as exception_:
        if is_timed_out.is_set():
            # Only the log shows it: the screen shows nothing of an update.
            raise WorkspaceError(
                f"The update stopped after {int(timeout_seconds)} seconds."
            ) from exception_
        raise WorkspaceError(_get_error_summary(exception_)) from exception_
    finally:
        repo.close()


def update_submodules(
    folder: str,
    *,
    git_access: Optional[GitAccess] = None,
    gate: Optional[ProjectGate] = None,
    runtime: Optional[ProjectRuntime] = None,
    timeout_seconds: Optional[float] = PULL_TIMEOUT_SECONDS,
) -> SubmoduleReport:
    """
    Bring each submodule of the project, at every level, to the commit that
    the project names. The report holds the absolute paths of the submodules
    whose files changed, and a warning for each part that was left out.

    A project without submodules costs no Git command. A submodule that is on
    another server than the project is left out before anything is taken from
    the network, and so is a submodule that has changes that are only on this
    computer. A submodule that cannot be brought (a server that does not
    answer, a private part) is left out too. Each gives a warning, and the
    other parts go on. An address of SSH on the same host as the project is
    brought over HTTPS, with the token of the session.

    The network does not hold the gate: the parts are downloaded outside of
    it, and each download stops after the timeout (None: no limit, the speed
    limit of Git alone stops a transfer that is blocked). The gate is held for
    the change of the files only, so a save and the update never cross. With
    the runtime of the project, nothing changes while a page has an editor
    open: the function raises UpdateDeferredError (the caller tries again when
    the editors are closed). When files change, the server of the project is
    told at the same time, with the gate held.
    """
    report = SubmoduleReport()
    if not os.path.isfile(os.path.join(folder, ".gitmodules")):
        return report
    origin_url = _read_origin_url(folder)
    if origin_url is None:
        # No server to compare with. The fetch that came first failed.
        return report
    access = git_access if git_access is not None else GitAccess()
    local_environment = access.build_environment(is_network=False)
    try:
        repo = Repo(folder)
        try:
            paths = list(_read_module_paths(repo, local_environment).values())
        finally:
            repo.close()
        if len(paths) == 0 or not _needs_submodule_update(
            folder, local_environment, paths
        ):
            return report
    except (GitError, OSError, ValueError) as exception_:
        _add_warning(
            report,
            folder,
            _get_parts_failure_text(),
            _get_error_summary(exception_),
        )
        return report
    _update_submodule_tree(
        folder,
        folder,
        _get_server_of(origin_url),
        access,
        gate,
        runtime,
        timeout_seconds,
        report,
    )
    return report


def get_submodule_address(project_folder: str, url: str) -> str:
    """
    The absolute address that the application uses for a submodule that the
    user adds to the project: a relative address ("./", "../") is resolved
    against the address of the project, as Git does, and an address of SSH on
    the same host as the project becomes an address over HTTPS. It raises
    SubmoduleRefusedError when the address leads to another server than the
    one of the project: the token goes to that server only. Without an address
    of the project, the address stays as it is.
    """
    origin_url = _read_origin_url(project_folder)
    if origin_url is None:
        return url
    server = _get_server_of(origin_url)
    address = (
        _resolve_relative_address(origin_url, url)
        if url.startswith(("./", "../"))
        else url
    )
    web_address = _get_web_address(address, server)
    if web_address is not None:
        address = web_address
    if _get_server_of(address) != server:
        raise SubmoduleRefusedError(
            gettext(
                "This part is on another server (%(server)s) than the "
                "project (%(project_server)s): the application cannot add "
                "it. Choose an address on the same server."
            )
            % {"server": _get_server_of(address), "project_server": server}
        )
    return address


def restore_folder(full_path: str, was_folder_present: bool) -> None:
    """Put the folder back in its state before the clone."""
    if was_folder_present:
        # A folder that was empty before is emptied, not removed.
        _empty_folder(full_path)
    elif os.path.lexists(full_path):
        # The clone created the folder, and a part of it is there.
        _make_tree_writable(full_path)
        shutil.rmtree(full_path, ignore_errors=True)


def _has_update_to_apply(repo: Repo) -> bool:
    """True when the branch that is followed has commits that this one lacks."""
    count = repo.git.rev_list("--count", "HEAD..@{upstream}")
    return int(count) > 0


def _list_changed_paths(
    repo: Repo, head_before: Optional[str], head_after: Optional[str]
) -> List[str]:
    """The files that the update changed, as absolute paths."""
    if head_before is None or head_after is None:
        return []
    # "-z": Git writes the names as they are, separated by a NUL. Without it,
    # a name with an accent is quoted, with its bytes in octal.
    names = str(repo.git.diff("--name-only", "-z", head_before, head_after))
    root = str(repo.working_tree_dir)
    return [
        os.path.join(root, name_) for name_ in names.split("\0") if name_ != ""
    ]


def _fetch(
    repo: Repo, timeout_seconds: float, is_timed_out: threading.Event
) -> None:
    command = [_get_git_executable(), "fetch"]
    process = repo.git.execute(
        command, as_process=True, start_new_session=os.name != "nt"
    )
    _run_stoppable(process, timeout_seconds, is_timed_out, command)


def _run_stoppable(
    process: Any,
    timeout_seconds: Optional[float],
    is_timed_out: threading.Event,
    command: List[str],
) -> None:
    """
    Wait for a command of Git that runs as a process, and stop it with the
    programs that it started when it lasts more than the timeout. Without a
    timeout, it is not stopped. It raises GitCommandError when the command
    fails.
    """
    timer: Optional[threading.Timer] = None
    if timeout_seconds is not None:
        timer = threading.Timer(
            timeout_seconds, _stop_process, args=(process, is_timed_out)
        )
        timer.daemon = True
        timer.start()
    try:
        # Reads both streams while the command runs: a long list of the
        # changed files would otherwise fill the pipe and stop Git.
        _, errors = process.communicate()
    finally:
        if timer is not None:
            timer.cancel()
    if process.proc.returncode != 0:
        raise GitCommandError(command, process.proc.returncode, errors)


def _stop_process(process: Any, is_timed_out: threading.Event) -> None:
    """
    Stop the command and the programs that it started: the one that talks to
    the server is a child of Git and keeps the pipes open. The command runs in
    its own group (a session on POSIX), which is stopped as a whole.
    """
    is_timed_out.set()
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.proc.pid)],
                capture_output=True,
                check=False,
                timeout=10,
                creationflags=get_hidden_window_flags(),
            )
        else:
            os.killpg(process.proc.pid, signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        pass


def _clone(clone_url: str, folder: str, git_access: GitAccess) -> List[str]:
    repo = Repo.clone_from(
        clone_url, folder, env=git_access.build_environment()
    )
    repo.close()
    # No timeout, as for the clone of the project: the speed limit of the
    # environment of the application stops a transfer that is blocked.
    return update_submodules(
        folder, git_access=git_access, timeout_seconds=None
    ).warnings


def _get_server_of(url: str) -> str:
    """
    The server of an address: its scheme and its host with the port, as in
    "https://gitlab.example.org". The scheme counts: "http" and "https" of the
    same host are two servers. A path of the computer gives "file://".
    """
    parts = urlsplit(normalize_clone_url(url))
    return f"{parts.scheme}://{parts.netloc}"


@dataclass
class _Part:
    """A submodule that the update brings: where it is and what it needs."""

    name: str
    # The path in the level that lists it, and its folder.
    path: str
    folder: str
    # The path from the root of the project, with "/", for the messages.
    relative_path: str
    address: str
    wanted_commit: str
    current_commit: Optional[str]


class _DownloadStoppedError(GitError):
    """The download of a part lasted more than the timeout."""


def _resolve_relative_address(origin_url: str, url: str) -> str:
    """
    The address that Git gives to a relative address of a submodule: each
    "../" removes the last element of the address of the project, each "./"
    nothing. It is not the resolution of a link on a web page: more "../" than
    elements go on, and the host is an element too.
    """
    base = origin_url.rstrip("/")
    rest = url
    while True:
        if rest.startswith("./"):
            rest = rest[len("./") :]
        elif rest.startswith("../"):
            rest = rest[len("../") :]
            base = base.rsplit("/", 1)[0] if "/" in base else ""
        else:
            break
    return f"{base}/{rest}"


def _get_web_address(address: str, server: str) -> Optional[str]:
    """
    The address over HTTPS (or HTTP, as the server is) of an address of SSH on
    the host of the server, None for any other address. The user name and the
    port of SSH do not count: the scheme and the port are the ones of the
    server.
    """
    parts = urlsplit(normalize_clone_url(address))
    server_parts = urlsplit(server)
    if parts.scheme != "ssh" or server_parts.scheme not in ("https", "http"):
        return None
    if parts.hostname is None or parts.hostname != server_parts.hostname:
        return None
    if parts.path == "":
        return None
    return f"{server}{parts.path}.git"


def _needs_submodule_update(
    folder: str, environment: Dict[str, str], paths: List[str]
) -> bool:
    """
    True when a submodule is not as the project names it: not brought yet,
    at another commit, or in conflict. It runs no command of the network.
    A link without an entry in ".gitmodules" at a lower level makes Git fail:
    the walk of the tree then decides, and it ignores such a link.
    """
    repo = Repo(folder)
    try:
        output = str(
            repo.git.submodule(
                "status", "--recursive", "--", *paths, env=environment
            )
        )
    except GitCommandError as exception_:
        logger.info(
            "The state of the submodules of %s is not known (%s): they are "
            "walked.",
            folder,
            _get_error_summary(exception_),
        )
        return True
    finally:
        repo.close()
    return any(
        not line_.startswith(" ")
        for line_ in output.splitlines()
        if line_ != ""
    )


def _update_submodule_tree(
    root: str,
    folder: str,
    server: str,
    access: GitAccess,
    gate: Optional[ProjectGate],
    runtime: Optional[ProjectRuntime],
    timeout_seconds: Optional[float],
    report: SubmoduleReport,
) -> None:
    """
    Bring the submodules of the repository in the folder, then theirs. The root
    is the folder of the project, the server is always the one of the project
    at the head of the tree, and the report is shared by all the levels.

    A failure of a level, or of a part, gives a warning and stops that level or
    that part only: it raises nothing but UpdateDeferredError (and what the
    runtime raises when it applies the update).
    """
    try:
        parts, level_gitdir = _find_parts(root, folder, server, access, report)
    except UnsafeRepositoryError as error_:
        _add_warning(report, root, str(error_), str(error_))
        return
    except (GitError, OSError, ValueError) as exception_:
        _add_warning(
            report,
            root,
            _get_level_failure_text(root, folder),
            _get_error_summary(exception_),
        )
        return
    to_extract = [
        part_ for part_ in parts if part_.current_commit != part_.wanted_commit
    ]
    failed_paths: Set[str] = set()
    if len(to_extract) > 0:
        # The network, outside of the gate.
        ready = _download_parts(
            root,
            folder,
            level_gitdir,
            to_extract,
            access,
            timeout_seconds,
            report,
        )
        failed_paths.update(part_.path for part_ in to_extract)
        failed_paths.difference_update(part_.path for part_ in ready)
        if len(ready) > 0:
            failed_paths.update(
                _extract_parts(
                    root, folder, ready, access, gate, runtime, report
                )
            )
    for part_ in parts:
        if (
            part_.path not in failed_paths
            and _get_submodule_commit(part_.folder) is not None
        ):
            _update_submodule_tree(
                root,
                part_.folder,
                server,
                access,
                gate,
                runtime,
                timeout_seconds,
                report,
            )


def _find_parts(
    root: str,
    folder: str,
    server: str,
    access: GitAccess,
    report: SubmoduleReport,
) -> Tuple[List[_Part], str]:
    """
    The submodules of one level that the update brings, and the folder of Git
    of that level. A part on another server and a part with changes that are
    only on this computer are left out, each with a warning. Nothing is taken
    from the network and no file of the working copy changes. The errors of
    Git are for the caller.
    """
    local_environment = access.build_environment(is_network=False)
    repo = Repo(folder)
    try:
        paths = _read_module_paths(repo, local_environment)
        if len(paths) == 0:
            return [], ""
        level_gitdir = str(
            repo.git.rev_parse("--absolute-git-dir", env=local_environment)
        )
        # ".gitmodules" comes from the project: a name whose folder of Git
        # would leave "modules" is left out, with no command for it.
        paths = _keep_safe_names(root, folder, level_gitdir, paths, report)
        if len(paths) == 0:
            return [], level_gitdir
        # Always with the paths: a link that ".gitmodules" does not list makes
        # Git fail when it is asked for all of them.
        repo.git.submodule("init", "--", *paths.values(), env=local_environment)
        # An address that changed in ".gitmodules" passes into the
        # configuration of the repository.
        repo.git.submodule("sync", "--", *paths.values(), env=local_environment)
        check_repository_for_network(folder, local_environment)
        addresses = _read_configuration_values(
            repo,
            local_environment,
            "--local",
            pattern=r"^submodule\..*\.url$",
            suffix=".url",
        )
        parts: List[_Part] = []
        for name_, path_ in paths.items():
            if name_ not in addresses:
                continue
            part = _read_part(
                root,
                folder,
                server,
                repo,
                level_gitdir,
                name_,
                path_,
                addresses[name_],
                local_environment,
                report,
            )
            if part is not None:
                parts.append(part)
        return parts, level_gitdir
    finally:
        repo.close()


def _read_part(
    root: str,
    folder: str,
    server: str,
    repo: Repo,
    level_gitdir: str,
    name: str,
    path: str,
    configured_address: str,
    environment: Dict[str, str],
    report: SubmoduleReport,
) -> Optional[_Part]:
    """
    The part of the submodule "name", or None when the update leaves it out.
    The address is the one that Git resolved and wrote in the configuration,
    never the text of ".gitmodules": a relative address can leave the server.
    """
    part_folder = os.path.normpath(os.path.join(folder, path))
    relative_path = _get_relative_path(root, part_folder)
    address = configured_address
    web_address = _get_web_address(configured_address, server)
    if web_address is not None:
        # The configuration is made again from ".gitmodules" at each update
        # ("sync"), so the address is written again each time, in the
        # repository and in the one of the part when it exists.
        address = web_address
        repo.git.config(
            "--local", f"submodule.{name}.url", web_address, env=environment
        )
        part_gitdir = _get_part_gitdir(level_gitdir, name, part_folder)
        if os.path.isdir(part_gitdir):
            repo.git.execute(
                [
                    _get_git_executable(),
                    f"--git-dir={part_gitdir}",
                    "config",
                    "remote.origin.url",
                    web_address,
                ],
                env=environment,
            )
    if _get_server_of(address) != server:
        text = gettext(
            "A part of the project, %(path)s, is on another server "
            "(%(server)s) than the project (%(project_server)s): the "
            "application cannot bring it. Ask the administrator of the "
            "project to put it on the same server."
        ) % {
            "path": relative_path,
            "server": _get_server_of(address),
            "project_server": server,
        }
        _add_warning(report, root, text, text)
        return None
    try:
        wanted_commit = str(repo.git.rev_parse(f"HEAD:{path}", env=environment))
    except GitCommandError:
        # The project does not link this path: the update skips it.
        return None
    current_commit = _get_submodule_commit(part_folder)
    if _has_local_work(part_folder, current_commit, wanted_commit, environment):
        text = gettext(
            "The part of the project, %(path)s, has changes that are only "
            "on this computer. The update leaves them as they are and does "
            "not bring this part. Ask the administrator of the project what "
            "to do with them."
        ) % {"path": relative_path}
        _add_warning(report, root, text, text)
        return None
    return _Part(
        name=name,
        path=path,
        folder=part_folder,
        relative_path=relative_path,
        address=address,
        wanted_commit=wanted_commit,
        current_commit=current_commit,
    )


def _has_local_work(
    folder: str,
    current_commit: Optional[str],
    wanted_commit: str,
    environment: Dict[str, str],
) -> bool:
    """
    True when a submodule has a commit that exists only on this computer and
    that the project does not name: bringing the submodule to the commit of
    the project would leave that work on no branch. A commit that a branch or
    a tag of the server holds is not local work. Nothing is changed. It runs
    no command of the network.
    """
    if current_commit is None or current_commit == wanted_commit:
        return False
    repo = Repo(folder)
    try:
        local_commit = str(
            repo.git.rev_list(
                "-n",
                "1",
                "HEAD",
                "--not",
                "--remotes",
                "--tags",
                env=environment,
            )
        )
    finally:
        repo.close()
    return local_commit != ""


def _download_parts(
    root: str,
    folder: str,
    level_gitdir: str,
    parts: List[_Part],
    access: GitAccess,
    timeout_seconds: Optional[float],
    report: SubmoduleReport,
) -> List[_Part]:
    """
    Bring what the parts need into their folders of Git, so that the change of
    the files that follows needs no network. It returns the parts that are
    ready. It never holds the gate. A part whose download fails or lasts more
    than the timeout gives a warning.
    """
    local_environment = access.build_environment(is_network=False)
    network_environment = access.build_environment()
    git = Git(folder)
    ready: List[_Part] = []
    for part_ in parts:
        try:
            _download_part(
                git,
                level_gitdir,
                part_,
                local_environment,
                network_environment,
                timeout_seconds,
            )
        except (GitError, OSError, ValueError) as exception_:
            _add_warning(
                report,
                root,
                _get_part_failure_text(part_.relative_path),
                _get_error_summary(exception_),
            )
            continue
        ready.append(part_)
    return ready


def _download_part(
    git: Git,
    level_gitdir: str,
    part: _Part,
    local_environment: Dict[str, str],
    network_environment: Dict[str, str],
    timeout_seconds: Optional[float],
) -> None:
    part_gitdir = _get_part_gitdir(level_gitdir, part.name, part.folder)
    if os.path.isdir(part_gitdir):
        if not _has_commit(
            git, part_gitdir, part.wanted_commit, local_environment
        ):
            # The address that the update checked, not an older one that the
            # folder of Git of a part not brought yet may still hold.
            git.execute(
                [
                    _get_git_executable(),
                    f"--git-dir={part_gitdir}",
                    "config",
                    "remote.origin.url",
                    part.address,
                ],
                env=local_environment,
            )
            _run_network_command(
                git,
                [f"--git-dir={part_gitdir}", "fetch", "origin"],
                network_environment,
                timeout_seconds,
            )
        return
    parent = os.path.dirname(part_gitdir)
    os.makedirs(parent, exist_ok=True)
    # The download goes into a folder that only this call knows, next to the
    # final one: other updates can run at the same time, and this call removes
    # only what it made.
    temporary = tempfile.mkdtemp(prefix="strictdoc-part-", dir=parent)
    try:
        # The clone has no files. Its folder of Git is the one that the update
        # looks for, once it is moved. The folder of the clone goes away, with
        # the link to it: a link left in the folder of the part would make Git
        # believe that the part is already there.
        _run_network_command(
            git,
            [
                "clone",
                "--no-checkout",
                f"--separate-git-dir={os.path.join(temporary, 'git')}",
                "--",
                part.address,
                os.path.join(temporary, "work"),
            ],
            network_environment,
            timeout_seconds,
        )
        try:
            os.rename(os.path.join(temporary, "git"), part_gitdir)
        except OSError:
            # Another update was faster: its folder stays and this one goes.
            if not os.path.isdir(part_gitdir):
                raise
    finally:
        _make_tree_writable(temporary)
        shutil.rmtree(temporary, ignore_errors=True)


def _has_commit(
    git: Git, part_gitdir: str, commit: str, environment: Dict[str, str]
) -> bool:
    """True when the folder of Git has the commit, with no network command."""
    try:
        git.execute(
            [
                _get_git_executable(),
                f"--git-dir={part_gitdir}",
                "cat-file",
                "-e",
                f"{commit}^{{commit}}",
            ],
            env=environment,
        )
    except GitCommandError:
        return False
    return True


def _run_network_command(
    git: Git,
    arguments: List[str],
    environment: Dict[str, str],
    timeout_seconds: Optional[float],
) -> None:
    """
    Run a command of Git that reaches the server. After the timeout, the
    command and the programs that it started are stopped.
    """
    command = [_get_git_executable(), *arguments]
    process = git.execute(
        command,
        as_process=True,
        env=environment,
        start_new_session=os.name != "nt",
    )
    is_timed_out = threading.Event()
    try:
        _run_stoppable(process, timeout_seconds, is_timed_out, command)
    except GitCommandError as exception_:
        if is_timed_out.is_set() and timeout_seconds is not None:
            raise _DownloadStoppedError(
                f"Stopped after {int(timeout_seconds)} seconds."
            ) from exception_
        raise


def _extract_parts(
    root: str,
    folder: str,
    parts: List[_Part],
    access: GitAccess,
    gate: Optional[ProjectGate],
    runtime: Optional[ProjectRuntime],
    report: SubmoduleReport,
) -> Set[str]:
    """
    Put the files of the parts at the commits that the project names, from
    what the folders of Git already have: the gate is held for this change
    only, and for the notice to the server of the project. It returns the
    paths of the parts that did not change, each with a warning.
    """
    local_environment = access.build_environment(is_network=False)
    failed_paths: Set[str] = set()
    with gate.hold() if gate is not None else nullcontext():
        if runtime is not None and runtime.leases.is_editing():
            raise UpdateDeferredError(
                "The update waits for the end of the typing."
            )
        failure: Optional[BaseException] = None
        repo: Optional[Repo] = None
        try:
            repo = Repo(folder)
            repo.git.submodule(
                "update",
                "--no-fetch",
                "--",
                *[part_.path for part_ in parts],
                env=local_environment,
            )
        except (GitError, OSError, ValueError) as exception_:
            failure = exception_
        finally:
            if repo is not None:
                repo.close()
        # A failure may come after some parts were brought.
        changed = [
            part_
            for part_ in parts
            if _get_submodule_commit(part_.folder) != part_.current_commit
        ]
        report.changed_paths.extend(part_.folder for part_ in changed)
        if failure is not None:
            for part_ in parts:
                if part_ not in changed:
                    failed_paths.add(part_.path)
                    _add_warning(
                        report,
                        root,
                        _get_part_failure_text(part_.relative_path),
                        _get_error_summary(failure),
                    )
        if runtime is not None and len(changed) > 0:
            runtime.apply_update([part_.folder for part_ in changed])
    return failed_paths


def _read_module_paths(
    repo: Repo, environment: Dict[str, str]
) -> Dict[str, str]:
    """
    The path of each submodule that ".gitmodules" lists, by name, for the ones
    that the project links too: Git fails when it is given a path that has no
    link.
    """
    paths = _read_configuration_values(
        repo,
        environment,
        "--file",
        ".gitmodules",
        pattern=r"^submodule\..*\.path$",
        suffix=".path",
    )
    if len(paths) == 0:
        return {}
    # "-z": a line is "<mode> <object> <stage>", a tab, the path, and a NUL.
    output = str(repo.git.ls_files("--stage", "-z", env=environment))
    linked: Set[str] = set()
    for item_ in output.split("\0"):
        details, _, path = item_.partition("\t")
        if details.startswith("160000 "):
            linked.add(path)
    return {name_: path_ for name_, path_ in paths.items() if path_ in linked}


def _get_part_gitdir(level_gitdir: str, name: str, folder: str) -> str:
    """
    The folder of Git of a part: the one that its working folder names when
    the part is there, else the one that Git makes for it in the level.
    """
    if _get_submodule_commit(folder) is not None:
        repo = Repo(folder)
        try:
            return str(repo.git.rev_parse("--absolute-git-dir"))
        finally:
            repo.close()
    # As Git builds it: the name is a path under "modules".
    return f"{level_gitdir}/modules/{name}"


def _keep_safe_names(
    root: str,
    folder: str,
    level_gitdir: str,
    paths: Dict[str, str],
    report: SubmoduleReport,
) -> Dict[str, str]:
    """
    The submodules whose folder of Git stays under "<level>/modules". The name
    comes from ".gitmodules", which any member of the project can change. A
    part left out gets a warning, and no command runs for it.
    """
    safe_paths: Dict[str, str] = {}
    for name_, path_ in paths.items():
        if _is_under_modules(level_gitdir, name_):
            safe_paths[name_] = path_
            continue
        part_folder = os.path.normpath(os.path.join(folder, path_))
        _add_warning(
            report,
            root,
            _get_part_failure_text(_get_relative_path(root, part_folder)),
            f"the name of the part leaves the folder of Git: {name_}",
        )
    return safe_paths


def _is_under_modules(level_gitdir: str, name: str) -> bool:
    modules = os.path.realpath(f"{level_gitdir}/modules")
    target = os.path.realpath(f"{level_gitdir}/modules/{name}")
    try:
        common = os.path.commonpath([modules, target])
    except ValueError:
        # Another drive.
        return False
    return common == modules and target != modules


def _get_git_executable() -> str:
    """The program of Git that GitPython runs (the one of the application)."""
    executable = Git.GIT_PYTHON_GIT_EXECUTABLE
    return executable if executable is not None else "git"


def _get_relative_path(root: str, folder: str) -> str:
    """The path of a folder from the root of the project, with "/"."""
    return os.path.relpath(folder, root).replace(os.sep, "/")


def _add_warning(
    report: SubmoduleReport, root: str, text: str, detail: str
) -> None:
    """Add a warning for the user, and write its detail once in the log."""
    logger.warning("A submodule of %s was not brought: %s", root, detail)
    report.warnings.append(text)


def _get_level_failure_text(root: str, folder: str) -> str:
    if os.path.normpath(folder) == os.path.normpath(root):
        return _get_parts_failure_text()
    return _get_part_failure_text(_get_relative_path(root, folder))


def _get_part_failure_text(path: str) -> str:
    return gettext(
        "A part of the project, %(path)s, could not be brought for now. The "
        "application tries again at the next update."
    ) % {"path": path}


def _get_parts_failure_text() -> str:
    return gettext(
        "A part of the project could not be brought for now. The application "
        "tries again at the next update."
    )


def _read_configuration_values(
    repo: Repo,
    environment: Dict[str, str],
    *selection: str,
    pattern: str,
    suffix: str,
) -> Dict[str, str]:
    """
    The entries "submodule.<name>.<suffix>" of a configuration, as the value of
    each name. With "-z", an entry ends with a NUL and its key is apart from
    its value by a line feed.
    """
    try:
        output = str(
            repo.git.config(
                "-z", *selection, "--get-regexp", pattern, env=environment
            )
        )
    except GitCommandError as exception_:
        if exception_.status == 1:
            # No entry.
            return {}
        raise
    values: Dict[str, str] = {}
    for item_ in output.split("\0"):
        if item_ == "":
            continue
        key, _, value = item_.partition("\n")
        values[key[len("submodule.") : -len(suffix)]] = value
    return values


def _get_submodule_commit(folder: str) -> Optional[str]:
    """The commit that a submodule has now, None before it is brought."""
    if not os.path.exists(os.path.join(folder, ".git")):
        return None
    try:
        repo = Repo(folder)
    except (GitError, OSError):
        return None
    try:
        return str(repo.git.rev_parse("HEAD"))
    except (GitError, ValueError):
        return None
    finally:
        repo.close()


def _check_folder(
    folder: str,
    clone_url: str,
    *,
    max_path_length: Optional[int],
    is_clone_required: bool,
) -> FolderCheck:
    if max_path_length is None and sys.platform == "win32":
        max_path_length = WINDOWS_MAX_FOLDER_PATH_LENGTH
    full_path = os.path.abspath(folder)
    if max_path_length is not None and len(full_path) > max_path_length:
        return _refuse(
            gettext(
                "The path of the folder is too long (%(length)s characters, "
                "the limit is %(limit)s). Choose a shorter path."
            )
            % {"length": len(full_path), "limit": max_path_length}
        )
    if not os.path.exists(full_path):
        return _refuse(
            gettext("The folder %(folder)s does not exist.")
            % {"folder": full_path}
        )
    if not os.path.isdir(full_path):
        return _refuse(
            gettext("%(folder)s is not a folder.") % {"folder": full_path}
        )
    if len(os.listdir(full_path)) == 0:
        if is_clone_required:
            return _refuse(
                gettext(
                    "The folder %(folder)s is empty. Choose a folder that "
                    "holds a copy of this project."
                )
                % {"folder": full_path}
            )
        return FolderCheck(FolderStatus.EMPTY)

    origin_url = _read_origin_url(full_path)
    if origin_url is not None and has_credentials_in_url(origin_url):
        # The reason does not show the address: it holds a secret.
        return _refuse(
            gettext(
                "The folder %(folder)s holds a clone whose address has a "
                "user name or a password. Choose another folder."
            )
            % {"folder": full_path}
        )
    if origin_url is None:
        if is_clone_required:
            return _refuse(
                gettext(
                    "The folder %(folder)s does not hold this project. "
                    "Choose a folder that holds a copy of it."
                )
                % {"folder": full_path}
            )
        return _refuse(
            gettext(
                "The folder %(folder)s is not empty and does not hold this "
                "project. Choose an empty folder."
            )
            % {"folder": full_path}
        )
    address_match = match_project_address(origin_url, clone_url)
    if address_match is AddressMatch.SAME:
        return FolderCheck(FolderStatus.SAME_REPOSITORY)
    if address_match is AddressMatch.OTHER_ADDRESS:
        return _refuse(
            gettext(
                "The folder %(folder)s holds this project, received from "
                "another address (%(url)s). The application uses "
                "%(expected)s: choose another copy, or change the address "
                "of this one."
            )
            % {
                "folder": full_path,
                "url": normalize_clone_url(origin_url),
                "expected": clone_url,
            }
        )
    return _refuse(
        gettext(
            "The folder %(folder)s holds the clone of another project: %(url)s."
        )
        % {"folder": full_path, "url": normalize_clone_url(origin_url)}
    )


def _refuse(reason: str) -> FolderCheck:
    return FolderCheck(FolderStatus.REFUSED, reason)


def _read_origin_url(folder: str) -> Optional[str]:
    """The URL of the remote "origin" of the Git repository of the folder."""
    try:
        repo = Repo(folder)
    except (InvalidGitRepositoryError, GitError, OSError):
        return None
    try:
        for remote_ in repo.remotes:
            if remote_.name == REMOTE_NAME:
                url: str = remote_.url
                return url
        return None
    except (GitError, OSError, ValueError):
        return None
    finally:
        repo.close()


def _get_clone_failed_message(summary: str) -> str:
    return gettext("The clone of the project failed: %(reason)s") % {
        "reason": summary
    }


def _get_error_summary(exception: BaseException) -> str:
    """
    The line of the error that Git printed ("fatal: repository ... does not
    exist"), or else the first line of the error.
    """
    stderr = getattr(exception, "stderr", None)
    text = (
        stderr
        if isinstance(stderr, str) and stderr.strip() != ""
        else str(exception)
    )
    lines = [
        line_.strip() for line_ in text.splitlines() if line_.strip() != ""
    ]
    fatal_lines = [
        line_
        for line_ in lines
        if line_.lower().startswith(("fatal:", "error:"))
    ]
    if len(fatal_lines) > 0:
        return fatal_lines[-1]
    return lines[0] if len(lines) > 0 else type(exception).__name__


def _empty_folder(folder: str) -> None:
    """Remove what is inside the folder, not the folder itself."""
    if not os.path.isdir(folder):
        return
    for name_ in os.listdir(folder):
        path = os.path.join(folder, name_)
        if os.path.isdir(path) and not os.path.islink(path):
            _make_tree_writable(path)
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.unlink(path)
            except OSError:
                pass


def _make_tree_writable(path: str) -> None:
    # The files of the objects of Git are read-only, which Windows refuses to
    # remove.
    for root_, directories_, files_ in os.walk(path):
        for directory_ in directories_:
            _try_chmod(os.path.join(root_, directory_), stat.S_IRWXU)
        for file_ in files_:
            _try_chmod(os.path.join(root_, file_), stat.S_IREAD | stat.S_IWRITE)


def _try_chmod(path: str, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass
