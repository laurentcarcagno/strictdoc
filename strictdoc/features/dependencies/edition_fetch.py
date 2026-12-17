"""
The fetch of the edition of a document that a project depends on.

For each dependency of strictdoc_dependencies.json, the tag
<UID>/<edition> of the upstream project is fetched into a mirror, a Git
repository of the cache, and its tree is extracted in a folder of the cache.
The reading of the dependencies (find_edition_folder of locations.py) never
opens a connection: it reads the last complete extraction.

What the fetch does and does not do:

- The address comes from get_upstream_url (the server of the settings and the
  root of the projects), never from the file. Only the tag that is followed
  is fetched, with a depth of 1 and no other tag, no branch and no
  submodule. The mirror has no remote: the address is given to each command.
- The token of the user goes to the server of the settings only, in the
  environment of the Git process that the credential helper reads. It is in
  no command line, no URL, no file of the cache, no message and no log. The
  output of the errors of Git is only classified, never kept.
- Nothing that comes from the upstream runs: the mirror is made with no
  template, its hooks folder is an empty folder of the cache, no filter,
  no submodule and no configuration of the computer apply to the commands that
  read or write it, and the links of the upstream are written as files.
- Without a network, a token or a server, the last extraction stays in use.
  A project or a tag that the server certainly does not have is removed from
  the cache.

The desktop (desktop_fetch.py) and the web (WebMirrorBackend) differ in the
Git service and in the way they give the token. This module imports nothing
of the desktop application.
"""

import logging
import os
import re
import shutil
import tempfile
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import (
    Dict,
    Iterator,
    List,
    Mapping,
    Optional,
    Protocol,
    Sequence,
    Set,
    Tuple,
    TypeVar,
    cast,
)
from urllib.parse import urlsplit

# GitPython refuses to be imported when the git program is missing, which
# would stop the whole server. With "quiet" only the use of Git fails.
os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")

from git import Git, GitCommandError, GitError, Repo  # noqa: E402

from strictdoc.features.dependencies.dependency_file import (  # noqa: E402
    Dependency,
    DependencyError,
    DependencyLoad,
    check_edition,
    get_shown_value,
    load_dependencies,
)
from strictdoc.features.dependencies.locations import (  # noqa: E402
    CACHE_FOLDER_NAME,
    COMMIT_PATTERN,
    CURRENT_FILE_NAME,
    EDITIONS_FOLDER_NAME,
    MIRRORS_FOLDER_NAME,
    find_edition_folder,
    get_dependency_cache_root,
    get_edition_path,
    get_hooks_path,
    get_mirror_path,
    get_upstream_url,
)
from strictdoc.features.dependencies.update_state import (  # noqa: E402
    read_edition_updates,
)
from strictdoc.features.document_versions.service import (  # noqa: E402
    commit_of_tag,
)
from strictdoc.features.git_config.config import GitConfig  # noqa: E402
from strictdoc.features.git_config.git_service import (  # noqa: E402
    GitService,
    GitServiceError,
)
from strictdoc.features.git_config.versioning import (  # noqa: E402
    DOCUMENT_TAG_SEPARATOR,
)
from strictdoc.features.i18n.i18n import gettext  # noqa: E402

logger = logging.getLogger(__name__)

# What one edition may weigh in the cache, in bytes and in files. The
# download itself is not limited here: the limits of the GitLab apply.
MAXIMUM_EDITION_BYTES = 256 * 1024 * 1024
MAXIMUM_EDITION_FILES = 20_000
# A command that reaches the server and moves less than a byte per second for
# this long fails. Git does it by itself, the same on every system: the
# kill_after_timeout of GitPython is not available on Windows.
LOW_SPEED_SECONDS = 30
ALLOWED_PROTOCOLS = "https:http:file"
# The name of a variable of the environment that holds a token: it is written
# in the command of the credential helper, so it holds nothing else.
TOKEN_ENV_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_DEFAULT_PORTS = {"http": 80, "https": 443}
_HOST_PATTERN = re.compile(r"^[a-z0-9._:-]+$")
# A token never holds a character that could add a line to the answer of the
# helper.
_TOKEN_PATTERN = re.compile(r"^[\x21-\x7e]+$")
_PARTIAL_SUFFIX = ".partial"
_BYTES_IN_MEGABYTE = 1024 * 1024

# The messages of Git about a lock that it cannot take: a local error, never a
# sign about the network. The lock of a command that was killed stays.
_LOCK_PATTERN = re.compile(
    r"cannot lock ref|unable to create '[^']*\.lock'"
    r"|another git process seems to be running"
)
_UNAUTHENTICATED_MARKS = (
    "returned error: 401",
    "authentication failed",
    "http basic: access denied",
    "could not read username",
    "could not read password",
    "terminal prompts disabled",
)
_DENIED_MARKS = (
    "returned error: 403",
    "returned error: 404",
    "not found",
    "could not be found",
    "not allowed to download",
    "does not appear to be a git repository",
)

_EnvironmentValue = TypeVar("_EnvironmentValue", str, Optional[str])

_cache_locks: Dict[str, threading.Lock] = {}
_cache_locks_guard = threading.Lock()


class EditionStatus(Enum):
    # The edition was fetched (or was already up to date) and is extracted.
    FETCHED = "fetched"
    # The server was not asked or did not answer: the last extraction stays.
    KEPT = "kept"
    # No extraction exists and none could be made.
    UNAVAILABLE = "unavailable"
    # The server has no such project, or the user cannot read it.
    DENIED = "denied"
    # The project has no such tag.
    MISSING_TAG = "missing_tag"
    # The edition is larger than the limits.
    TOO_LARGE = "too_large"


class FailureReason(Enum):
    """
    Why the server was not asked or did not give the edition.
    """

    UNREACHABLE = "unreachable"
    NO_TOKEN = "no_token"
    AUTHENTICATION = "authentication"
    NO_SERVER = "no_server"
    LOCAL_ERROR = "local_error"


class GitFailure(Enum):
    """
    What the error of a Git command that reaches a server says.
    """

    DENIED = "denied"
    AUTHENTICATION = "authentication"
    UNREACHABLE = "unreachable"
    # A lock of Git in the mirror: not a failure of the network.
    LOCAL = "local"


def classify_git_failure(stderr: str) -> GitFailure:
    """
    The kind of a failure of Git over the network, from what it printed.

    Only a certain signal of a refusal gives DENIED, which removes the cache of
    the project: an error that is not known is a server that is out of reach. A
    401 is a token that is wrong or has ended, not a right that is lacking. A
    lock that Git cannot take is LOCAL: the mirror is at fault, not the server.
    """
    text = stderr.lower()
    if _LOCK_PATTERN.search(text) is not None:
        return GitFailure.LOCAL
    if any(mark_ in text for mark_ in _UNAUTHENTICATED_MARKS):
        return GitFailure.AUTHENTICATION
    if any(mark_ in text for mark_ in _DENIED_MARKS):
        return GitFailure.DENIED
    return GitFailure.UNREACHABLE


@dataclass(frozen=True)
class EditionResult:
    dependency: Dependency
    status: EditionStatus
    # The folder of the extracted tree, None when there is none.
    folder: Optional[str] = None
    # Why the server was not used, for KEPT and UNAVAILABLE.
    reason: Optional[FailureReason] = None

    @property
    def is_available(self) -> bool:
        return self.folder is not None

    @property
    def message(self) -> str:
        """
        The text for the user, in the language of the moment.
        """
        template = self._get_template()
        if len(template) == 0:
            return ""
        dependency = self.dependency
        values = {
            "alias": get_shown_value(dependency.alias),
            "project": get_shown_value(dependency.project),
            "uid": get_shown_value(dependency.document),
            "edition": get_shown_value(dependency.edition),
            "size": str(MAXIMUM_EDITION_BYTES // _BYTES_IN_MEGABYTE),
            "count": str(MAXIMUM_EDITION_FILES),
        }
        return template % values

    def _get_template(self) -> str:
        if self.status is EditionStatus.KEPT:
            return _get_kept_template(self.reason)
        if self.status is EditionStatus.UNAVAILABLE:
            return _get_unavailable_template(self.reason)
        if self.status is EditionStatus.DENIED:
            return gettext(
                "The project %(project)s cannot be found on GitLab, or you "
                "have no access to it: the dependency %(alias)s is not "
                "shown."
            )
        if self.status is EditionStatus.MISSING_TAG:
            return gettext(
                "The project %(project)s has no edition %(edition)s of the "
                "document %(uid)s: the dependency %(alias)s is not shown."
            )
        if self.status is EditionStatus.TOO_LARGE:
            return gettext(
                "The edition %(edition)s of %(uid)s is larger than "
                "%(size)s megabytes or %(count)s files: the dependency "
                "%(alias)s is not shown."
            )
        return ""


@dataclass(frozen=True)
class DependencyFetch:
    load: DependencyLoad
    # One result per dependency, in the order of the file.
    results: Tuple[EditionResult, ...]
    # True when the cache was cleaned after the fetch.
    cleaned: bool


@dataclass(frozen=True)
class RemoteEditions:
    """
    The editions that the upstream project has for a document.
    """

    # The editions that name the document, in no particular order.
    editions: Tuple[str, ...]
    # Why the server was not asked or did not answer, else None.
    failure: Optional[FailureReason]
    # The server has no such project, or the user cannot read it.
    is_denied: bool


class EditionService(Protocol):
    """
    The Git operations that the fetch needs on a mirror.
    """

    def open_repository(self, path: str) -> Repo: ...

    def write_version_tree(
        self, path: str, tag: str, cache_folder: Path
    ) -> str: ...


class MirrorBackend(Protocol):
    """
    What differs between the desktop and the web.
    """

    def create_service(self, mirror_path: str) -> EditionService:
        """
        The Git service of a mirror, for the commands that stay local.
        """
        ...

    def get_local_environment(self) -> Dict[str, str]:
        """
        The environment of a command that stays local.

        It is the one of the creation of a mirror: isolated, with no token.
        """
        ...

    def get_network_environment(self) -> Optional[Dict[str, Optional[str]]]:
        """
        The environment of a command that reaches the server.

        The result is None when there is no token. The variables of the
        process that runs the application stay for Git: a value None is
        only dropped by Git.update_environment, it does not remove a variable
        that the process has. The configuration of the system and of the user
        is read, for the proxy and the certificates of the company.
        """
        ...


def append_config_entries(
    environment: Mapping[str, _EnvironmentValue],
    entries: Sequence[Tuple[str, str]],
) -> Dict[str, _EnvironmentValue]:
    """
    A copy of the environment with more entries of configuration.

    The new entries come after the ones that it has: Git reads the last value
    of a key.
    """
    result = dict(environment)
    count_text = result.get("GIT_CONFIG_COUNT")
    count = int(count_text) if count_text is not None else 0
    for key_, value_ in entries:
        result[f"GIT_CONFIG_KEY_{count}"] = key_
        result[f"GIT_CONFIG_VALUE_{count}"] = value_
        count += 1
    result["GIT_CONFIG_COUNT"] = str(count)
    return result


def get_isolation_entries(
    cache_root: str, *, is_network: bool
) -> Tuple[List[Tuple[str, str]], Dict[str, Optional[str]]]:
    """
    The settings that make a mirror run nothing of the upstream.

    They are the entries of configuration and the variables that every
    command of the mirrors gets, so that nothing of the upstream or of the
    computer runs. With is_network False (the commands that stay local) the
    configuration of the system and of the user is ignored too.
    """
    hooks_path = os.path.abspath(get_hooks_path(cache_root))
    os.makedirs(hooks_path, mode=0o700, exist_ok=True)
    entries = [
        ("core.hooksPath", hooks_path),
        ("core.fsmonitor", "false"),
        # A link of the upstream is written as a file that holds its text.
        ("core.symlinks", "false"),
        ("submodule.recurse", "false"),
        ("fetch.recurseSubmodules", "false"),
        ("gc.auto", "0"),
        ("maintenance.auto", "false"),
        ("transfer.fsckObjects", "true"),
    ]
    variables: Dict[str, Optional[str]] = {
        "LC_ALL": "C",
        "GIT_LFS_SKIP_SMUDGE": "1",
        # Git reads this variable after GIT_CONFIG_COUNT: a value that the
        # process inherited (from a hook or an alias of Git) would win.
        "GIT_CONFIG_PARAMETERS": "",
    }
    if not is_network:
        variables["GIT_CONFIG_NOSYSTEM"] = "1"
        variables["GIT_CONFIG_GLOBAL"] = os.devnull
    return entries, variables


def build_web_network_environment(
    gitlab_url: str, token_env: str, ca_bundle: str
) -> Optional[Dict[str, Optional[str]]]:
    """
    The environment of a command of the web server that reaches the GitLab.

    The result is None when there is no token to give it.

    The helper of credentials reads the variable that token_env names, in the
    environment that Git inherits from the server: the token is not in the
    dictionary. The helpers of the computer are cleared first, and the one
    of this function answers to "get" for the origin of gitlab_url only.
    """
    if TOKEN_ENV_PATTERN.fullmatch(token_env) is None:
        return None
    token = os.environ.get(token_env, "")
    if _TOKEN_PATTERN.fullmatch(token) is None:
        return None
    origin = _get_credential_origin(gitlab_url)
    if origin is None:
        return None
    helper = (
        '!f() { test "$1" = get || exit 0; echo username=oauth2; '
        f'echo "password=${token_env}"; }}; f'
    )
    entries = [
        ("credential.helper", ""),
        (f"credential.{origin}.helper", helper),
        # No header of authentication from a file of the computer.
        ("http.extraHeader", ""),
        # Git itself stops at an address with a password.
        ("transfer.credentialsInUrl", "die"),
    ]
    environment: Dict[str, Optional[str]] = {
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ASKPASS": "",
        "SSH_ASKPASS": "",
        "GCM_INTERACTIVE": "never",
        "GIT_ALLOW_PROTOCOL": ALLOWED_PROTOCOLS,
        "GIT_HTTP_LOW_SPEED_LIMIT": "1",
        "GIT_HTTP_LOW_SPEED_TIME": str(LOW_SPEED_SECONDS),
    }
    if len(ca_bundle) > 0:
        environment["GIT_SSL_CAINFO"] = ca_bundle
    return append_config_entries(environment, entries)


class WebMirrorGitService(GitService):
    """
    The Git service of a mirror on the web server.

    Every command has the isolated environment of the mirrors and no credential.
    The extraction of a tag is the one of GitService.write_files_at_commit, for
    a mirror whose root is the root of the repository.
    """

    def __init__(
        self, mirror_path: str, environment: Dict[str, str], ca_bundle: str
    ) -> None:
        super().__init__(mirror_path, ca_bundle=ca_bundle)
        self._environment: Dict[str, str] = dict(environment)

    def write_version_tree(
        self, path: str, tag: str, cache_folder: Path
    ) -> str:
        """
        Write the files of the tag in a folder named after its commit.

        The folder is in the cache folder, and the method gives it. The
        commit is read from the tags (the name is exact) and is the only
        thing that Git is given. A folder that exists is complete and is used
        as it is. The caller holds the lock of the cache.
        """
        commit = commit_of_tag(self, path, tag)
        if commit is None or COMMIT_PATTERN.fullmatch(commit) is None:
            raise GitServiceError("read failed: the version is not there.")
        return self.write_files_at_commit(path, commit, cache_folder)

    def _remote_environment(self, repo: Repo) -> Dict[str, str]:
        del repo
        found = dict(self._environment)
        if len(self.ca_bundle) > 0:
            found["GIT_SSL_CAINFO"] = self.ca_bundle
        return found


class WebMirrorBackend:
    """
    The mirrors of the web server.

    The token is the variable that token_env of the Git configuration names,
    and the server is its gitlab_url.
    """

    def __init__(self, git_config: GitConfig, cache_root: str) -> None:
        self._git_config: GitConfig = git_config
        self._cache_root: str = cache_root

    def create_service(self, mirror_path: str) -> EditionService:
        return WebMirrorGitService(
            mirror_path,
            self.get_local_environment(),
            self._git_config.ca_bundle,
        )

    def get_local_environment(self) -> Dict[str, str]:
        entries, variables = get_isolation_entries(
            self._cache_root, is_network=False
        )
        environment = {
            name_: value_
            for name_, value_ in variables.items()
            if value_ is not None
        }
        return append_config_entries(environment, entries)

    def get_network_environment(self) -> Optional[Dict[str, Optional[str]]]:
        environment = build_web_network_environment(
            self._git_config.gitlab_url,
            self._git_config.token_env,
            self._git_config.ca_bundle,
        )
        if environment is None:
            return None
        entries, variables = get_isolation_entries(
            self._cache_root, is_network=True
        )
        environment.update(variables)
        return append_config_entries(environment, entries)


def fetch_edition(
    backend: MirrorBackend,
    dependency: Dependency,
    *,
    upstream_url: Optional[str],
    cache_root: str,
    is_offline: bool = False,
) -> EditionResult:
    """
    Bring the edition of a dependency into the cache and extract it.

    Never raises: a failure is a status of the result. The fetches of one cache
    follow one another.

    A lock of Git that stays in the mirror (a command that was killed leaves
    one) would block it forever. The mirror is only a cache: under the lock
    of the cache it is removed and the fetch is made once more. If that fails
    again, the result is LOCAL_ERROR, and it does not stop the dependencies
    that follow.

    upstream_url None (no valid server) and is_offline True (the caller
    knows that the server is out of reach) make no connection. The
    mirror is made when the first connection is.
    """
    with get_cache_lock(cache_root):
        try:
            result = _fetch_or_recover(
                backend,
                dependency,
                upstream_url=upstream_url,
                cache_root=cache_root,
                is_offline=is_offline,
            )
        except (OSError, GitError, GitServiceError):
            result = _fall_back(
                backend, dependency, cache_root, FailureReason.LOCAL_ERROR
            )
    if result.status is not EditionStatus.FETCHED:
        # Never the output of Git: it can name what the user typed.
        logger.warning(
            "Dependency %s: %s (%s).",
            get_shown_value(dependency.alias),
            result.status.value,
            result.reason.value if result.reason is not None else "-",
        )
    return result


def list_remote_editions(
    backend: MirrorBackend,
    dependency: Dependency,
    *,
    upstream_url: Optional[str],
    cache_root: str,
    is_offline: bool = False,
) -> RemoteEditions:
    """
    The editions of the document that the upstream project has, from the tags
    <document>/<edition> of the server.

    Never raises: a failure is in the result, and nothing is removed from the
    cache. A tag of another document, a tag of the project, a branch and a name
    that is not an edition are left out; the name of the document is read
    exactly, with its case. upstream_url None and is_offline True make no
    connection. The mirror is made when the first connection is.
    """
    if upstream_url is None:
        return RemoteEditions((), FailureReason.NO_SERVER, False)
    if is_offline:
        return RemoteEditions((), FailureReason.UNREACHABLE, False)
    environment = backend.get_network_environment()
    if environment is None:
        return RemoteEditions((), FailureReason.NO_TOKEN, False)
    try:
        with get_cache_lock(cache_root):
            result = _list_remote_editions(
                backend, dependency, upstream_url, cache_root, environment
            )
    except (OSError, GitError, GitServiceError):
        result = RemoteEditions((), FailureReason.LOCAL_ERROR, False)
    reason = (
        "denied"
        if result.is_denied
        else (result.failure.value if result.failure is not None else None)
    )
    if reason is not None:
        # Never the output of Git: it can name what the user typed.
        logger.warning(
            "Dependency %s: the editions were not listed (%s).",
            get_shown_value(dependency.alias),
            reason,
        )
    return result


def get_cache_lock(cache_root: str) -> threading.Lock:
    """
    The lock of a cache: the fetches, the cleaning and the writing of the
    file of the proposals of one cache follow one another.
    """
    key = os.path.normcase(os.path.realpath(cache_root))
    with _cache_locks_guard:
        lock = _cache_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _cache_locks[key] = lock
    return lock


def fetch_dependencies(
    backend: MirrorBackend,
    project_root: str,
    *,
    server_url: str,
    projects_root: str,
    cache_root: str,
    own_project: Optional[str] = None,
    is_offline: bool = False,
) -> DependencyFetch:
    """
    Fetch the edition of every dependency of the project, then clean the cache.

    An invalid file gives no result and no cleaning (the user may be solving a
    conflict of the file); an absent file removes the whole cache of the
    dependencies. See remove_unused_cache for the cleaning. is_offline True
    (the caller knows that the server is out of reach) makes no connection.
    """
    load = load_dependencies(project_root, own_project=own_project)
    if not load.is_valid:
        return DependencyFetch(load, (), False)
    if not load.exists:
        cleaned = remove_unused_cache(
            backend, project_root, cache_root, own_project=own_project
        )
        return DependencyFetch(load, (), cleaned)
    results: List[EditionResult] = []
    for number_, dependency_ in enumerate(
        load.dependencies.dependencies, start=1
    ):
        try:
            upstream_url: Optional[str] = get_upstream_url(
                server_url, projects_root, dependency_.project, number=number_
            )
        except DependencyError:
            upstream_url = None
        result = fetch_edition(
            backend,
            dependency_,
            upstream_url=upstream_url,
            cache_root=cache_root,
            is_offline=is_offline,
        )
        if result.reason is FailureReason.UNREACHABLE:
            # The next ones do not wait for the same time limit.
            is_offline = True
        results.append(result)
    cleaned = remove_unused_cache(
        backend, project_root, cache_root, own_project=own_project
    )
    return DependencyFetch(load, tuple(results), cleaned)


def remove_unused_cache(
    backend: MirrorBackend,
    project_root: str,
    cache_root: str,
    *,
    own_project: Optional[str] = None,
) -> bool:
    """
    Keep in the cache what the dependencies name and nothing else.

    That is their mirrors, one tag per dependency in a mirror, their edition
    folders, and in each of these the tree that the file CURRENT names, which
    is never removed. The new edition that a dependency is offered (see
    update_state.py) is kept the same way while it is offered. The file of the
    dependencies is read again under the lock of the cache: a fetch that began
    with an older file does not remove what a later one has just fetched. An
    invalid file removes nothing, an absent file removes the whole cache of
    the dependencies. The result is True when the cache was cleaned. Never
    raises, never opens a connection.
    """
    with get_cache_lock(cache_root):
        load = load_dependencies(project_root, own_project=own_project)
        if not load.is_valid:
            return False
        if not load.exists:
            _remove_path(os.path.join(cache_root, CACHE_FOLDER_NAME))
            return True
        # The edition that an upstream project offers is kept like the one
        # that is followed, as long as the file of the proposals names it.
        dependencies = load.dependencies.dependencies + tuple(
            update_.candidate
            for update_ in read_edition_updates(
                cache_root, load.dependencies.dependencies
            )
        )
        cache_path = os.path.join(cache_root, CACHE_FOLDER_NAME)
        wanted_editions = {
            os.path.basename(get_edition_path(cache_root, dependency_))
            for dependency_ in dependencies
        }
        wanted_mirrors = {
            os.path.basename(get_mirror_path(cache_root, dependency_.project))
            for dependency_ in dependencies
        }
        _remove_unlisted(
            os.path.join(cache_path, EDITIONS_FOLDER_NAME), wanted_editions
        )
        _remove_unlisted(
            os.path.join(cache_path, MIRRORS_FOLDER_NAME), wanted_mirrors
        )
        for dependency_ in dependencies:
            _remove_old_trees(cache_root, dependency_)
        wanted_tags: Dict[str, Set[str]] = {}
        for dependency_ in dependencies:
            mirror = get_mirror_path(cache_root, dependency_.project)
            wanted_tags.setdefault(mirror, set()).add(dependency_.tag)
        for mirror_, tags_ in wanted_tags.items():
            _remove_unwanted_tags(backend, mirror_, tags_)
    return True


def fetch_web_dependencies(
    project_root: str,
    output_dir: str,
    git_config: Optional[GitConfig],
    *,
    own_project: Optional[str] = None,
) -> DependencyFetch:
    """
    Fetch the dependencies of a project of the web server.

    The GitLab is the one of the Git configuration and the root of the projects
    is its group_path, the group where the web creates the repositories. Without
    a Git configuration, no dependency is fetched and the last extractions stay.
    """
    cache_root = get_dependency_cache_root(output_dir)
    if git_config is None:
        return fetch_dependencies(
            WebMirrorBackend(GitConfig(gitlab_url=""), cache_root),
            project_root,
            server_url="",
            projects_root="",
            cache_root=cache_root,
            own_project=own_project,
        )
    return fetch_dependencies(
        WebMirrorBackend(git_config, cache_root),
        project_root,
        server_url=git_config.gitlab_url,
        projects_root=git_config.group_path,
        cache_root=cache_root,
        own_project=own_project,
    )


class _LockFailure(GitServiceError):
    """
    A lock of Git blocks the mirror.

    The message is fixed: it never holds what Git printed.
    """


class _NetworkFailure(Exception):
    def __init__(self, failure: GitFailure) -> None:
        super().__init__(failure.value)
        self.failure: GitFailure = failure


def _get_kept_template(reason: Optional[FailureReason]) -> str:
    if reason is FailureReason.UNREACHABLE:
        return gettext(
            "GitLab cannot be reached: the dependency %(alias)s shows the "
            "edition %(edition)s of %(uid)s fetched before."
        )
    if reason is FailureReason.NO_TOKEN:
        return gettext(
            "There is no access token for GitLab: the dependency %(alias)s "
            "shows the edition %(edition)s of %(uid)s fetched before."
        )
    if reason is FailureReason.AUTHENTICATION:
        return gettext(
            "GitLab refused the access token: the dependency %(alias)s "
            "shows the edition %(edition)s of %(uid)s fetched before."
        )
    if reason is FailureReason.NO_SERVER:
        return gettext(
            "The settings give no valid GitLab address: the dependency "
            "%(alias)s shows the edition %(edition)s of %(uid)s fetched "
            "before."
        )
    if reason is FailureReason.LOCAL_ERROR:
        return gettext(
            "The cache of the dependency %(alias)s cannot be updated: it "
            "shows the edition %(edition)s of %(uid)s fetched before."
        )
    return ""


def _get_unavailable_template(reason: Optional[FailureReason]) -> str:
    if reason is FailureReason.UNREACHABLE:
        return gettext(
            "GitLab cannot be reached: the edition %(edition)s of %(uid)s "
            "(dependency %(alias)s) has never been fetched."
        )
    if reason is FailureReason.NO_TOKEN:
        return gettext(
            "There is no access token for GitLab: the edition %(edition)s "
            "of %(uid)s (dependency %(alias)s) cannot be fetched."
        )
    if reason is FailureReason.AUTHENTICATION:
        return gettext(
            "GitLab refused the access token: the edition %(edition)s of "
            "%(uid)s (dependency %(alias)s) cannot be fetched."
        )
    if reason is FailureReason.NO_SERVER:
        return gettext(
            "The settings give no valid GitLab address: the edition "
            "%(edition)s of %(uid)s (dependency %(alias)s) cannot be "
            "fetched."
        )
    if reason is FailureReason.LOCAL_ERROR:
        return gettext(
            "The edition %(edition)s of %(uid)s (dependency %(alias)s) "
            "cannot be written in the cache."
        )
    return ""


def _get_credential_origin(gitlab_url: str) -> Optional[str]:
    """
    The origin of a GitLab for the configuration of Git.

    It is the scheme, the host and the port when it is not the one of the
    scheme. None when the address is not one of a web server. Copy of
    get_credential_origin of features/desktop/git_access.py, which the web
    cannot import.
    """
    parts = urlsplit(gitlab_url.strip())
    scheme = parts.scheme.lower()
    hostname = parts.hostname
    if scheme not in _DEFAULT_PORTS or hostname is None:
        return None
    if _HOST_PATTERN.match(hostname) is None:
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    host = f"[{hostname}]" if ":" in hostname else hostname
    if port is not None and port != _DEFAULT_PORTS[scheme]:
        host = f"{host}:{port}"
    return f"{scheme}://{host}"


def _fetch_or_recover(
    backend: MirrorBackend,
    dependency: Dependency,
    *,
    upstream_url: Optional[str],
    cache_root: str,
    is_offline: bool,
) -> EditionResult:
    try:
        return _fetch_edition(
            backend,
            dependency,
            upstream_url=upstream_url,
            cache_root=cache_root,
            is_offline=is_offline,
        )
    except (OSError, GitError, GitServiceError) as error:
        if not _is_lock_failure(error):
            raise
    _remove_path(get_mirror_path(cache_root, dependency.project))
    return _fetch_edition(
        backend,
        dependency,
        upstream_url=upstream_url,
        cache_root=cache_root,
        is_offline=is_offline,
    )


def _is_lock_failure(error: Exception) -> bool:
    if isinstance(error, _LockFailure):
        return True
    text = (
        str(error.stderr) if isinstance(error, GitCommandError) else str(error)
    )
    return classify_git_failure(text) is GitFailure.LOCAL


def _fetch_edition(
    backend: MirrorBackend,
    dependency: Dependency,
    *,
    upstream_url: Optional[str],
    cache_root: str,
    is_offline: bool,
) -> EditionResult:
    if upstream_url is None:
        return _fall_back(
            backend, dependency, cache_root, FailureReason.NO_SERVER
        )
    if is_offline:
        return _fall_back(
            backend, dependency, cache_root, FailureReason.UNREACHABLE
        )
    environment = backend.get_network_environment()
    if environment is None:
        return _fall_back(
            backend, dependency, cache_root, FailureReason.NO_TOKEN
        )
    mirror = get_mirror_path(cache_root, dependency.project)
    _ensure_mirror(backend, mirror)
    service = backend.create_service(mirror)
    tag = dependency.tag
    try:
        remote_commit = _read_remote_commit(
            mirror, upstream_url, tag, environment
        )
        if remote_commit is not None:
            if _read_local_commit(service, mirror, tag) != remote_commit:
                _fetch_tag(mirror, upstream_url, tag, environment)
    except _NetworkFailure as failure_:
        if failure_.failure is GitFailure.LOCAL:
            raise _LockFailure("A lock of Git blocks the mirror.") from None
        return _handle_failure(
            backend, dependency, cache_root, failure_.failure
        )
    if remote_commit is None:
        _delete_tags(service, mirror, [tag])
        _remove_path(get_edition_path(cache_root, dependency))
        return EditionResult(dependency, EditionStatus.MISSING_TAG)
    return _extract(service, mirror, dependency, cache_root)


def _handle_failure(
    backend: MirrorBackend,
    dependency: Dependency,
    cache_root: str,
    failure: GitFailure,
) -> EditionResult:
    if failure is GitFailure.DENIED:
        # What the user may no longer read is not kept.
        _remove_path(get_mirror_path(cache_root, dependency.project))
        _remove_path(get_edition_path(cache_root, dependency))
        return EditionResult(dependency, EditionStatus.DENIED)
    reason = (
        FailureReason.AUTHENTICATION
        if failure is GitFailure.AUTHENTICATION
        else FailureReason.UNREACHABLE
    )
    return _fall_back(backend, dependency, cache_root, reason)


def _fall_back(
    backend: MirrorBackend,
    dependency: Dependency,
    cache_root: str,
    reason: FailureReason,
) -> EditionResult:
    """
    The result when the server gave nothing.

    It is the last extraction, else the one that the mirror can make with no
    network, else nothing.
    """
    folder = find_edition_folder(cache_root, dependency)
    if folder is not None:
        return EditionResult(dependency, EditionStatus.KEPT, folder, reason)
    mirror = get_mirror_path(cache_root, dependency.project)
    try:
        if os.path.isdir(os.path.join(mirror, ".git")):
            service = backend.create_service(mirror)
            if _find_commit(service, mirror, dependency.tag) is not None:
                extracted = _extract(service, mirror, dependency, cache_root)
                if extracted.status is not EditionStatus.FETCHED:
                    return extracted
                return EditionResult(
                    dependency, EditionStatus.KEPT, extracted.folder, reason
                )
    except (OSError, GitError, GitServiceError):
        pass
    return EditionResult(dependency, EditionStatus.UNAVAILABLE, None, reason)


def _extract(
    service: EditionService,
    mirror: str,
    dependency: Dependency,
    cache_root: str,
) -> EditionResult:
    """
    Write the tree of the tag of the mirror, unless it is too large.
    """
    tag = dependency.tag
    edition_path = get_edition_path(cache_root, dependency)
    commit = _find_commit(service, mirror, tag)
    if commit is None or COMMIT_PATTERN.fullmatch(commit) is None:
        raise GitServiceError("read failed: the tag is not in the mirror.")
    if _is_too_large(service, mirror, commit):
        _delete_tags(service, mirror, [tag])
        _remove_path(edition_path)
        return EditionResult(dependency, EditionStatus.TOO_LARGE)
    service.write_version_tree(mirror, tag, Path(edition_path))
    _write_current(edition_path, commit)
    _remove_other_entries(edition_path, {CURRENT_FILE_NAME, commit})
    return EditionResult(
        dependency, EditionStatus.FETCHED, os.path.join(edition_path, commit)
    )


def _find_commit(
    service: EditionService, mirror: str, tag: str
) -> Optional[str]:
    # Every service of the mirrors is a GitService.
    return commit_of_tag(cast(GitService, service), mirror, tag)


def _ensure_mirror(backend: MirrorBackend, mirror: str) -> None:
    if os.path.isdir(os.path.join(mirror, ".git")):
        return
    _remove_path(mirror)
    partial = mirror + _PARTIAL_SUFFIX
    parent = os.path.dirname(mirror)
    os.makedirs(parent, exist_ok=True)
    _remove_path(partial)
    try:
        git = Git(parent)
        git.update_environment(**backend.get_local_environment())
        # No template: no hook is copied in the mirror.
        git.init("--quiet", "--template=", partial)
        try:
            os.replace(partial, mirror)
        except OSError:
            # A mirror that another process made in the meantime is as good.
            if not os.path.isdir(os.path.join(mirror, ".git")):
                raise
    finally:
        _remove_path(partial)


@contextmanager
def _open_network_repository(
    mirror: str, environment: Mapping[str, Optional[str]]
) -> Iterator[Repo]:
    repo = Repo(mirror)
    try:
        repo.git.update_environment(**environment)
        yield repo
    finally:
        repo.close()


def _read_remote_commit(
    mirror: str,
    upstream_url: str,
    tag: str,
    environment: Mapping[str, Optional[str]],
) -> Optional[str]:
    """
    The commit that the tag marks on the server.

    The result is None when the server has no tag of exactly this name. The
    pattern of "ls-remote" matches the end of a name: only the lines of the
    exact reference are used.
    """
    name = f"refs/tags/{tag}"
    with _open_network_repository(mirror, environment) as repo:
        try:
            output = str(repo.git.ls_remote(upstream_url, name))
        except GitCommandError as error:
            # "ls-remote" takes no lock in the mirror: a lock left there is
            # no explanation of its failure.
            raise _NetworkFailure(
                classify_git_failure(str(error.stderr))
            ) from None
    direct: Optional[str] = None
    peeled: Optional[str] = None
    for line_ in output.splitlines():
        commit, _, reference = line_.partition("\t")
        if COMMIT_PATTERN.fullmatch(commit) is None:
            continue
        if reference == name:
            direct = commit
        elif reference == f"{name}^{{}}":
            peeled = commit
    return peeled if peeled is not None else direct


def _list_remote_editions(
    backend: MirrorBackend,
    dependency: Dependency,
    upstream_url: str,
    cache_root: str,
    environment: Mapping[str, Optional[str]],
) -> RemoteEditions:
    mirror = get_mirror_path(cache_root, dependency.project)
    _ensure_mirror(backend, mirror)
    try:
        with _open_network_repository(mirror, environment) as repo:
            output = str(repo.git.ls_remote("--tags", "--refs", upstream_url))
    except GitCommandError as error:
        failure = classify_git_failure(str(error.stderr))
        if failure is GitFailure.DENIED:
            return RemoteEditions((), None, True)
        if failure is GitFailure.AUTHENTICATION:
            return RemoteEditions((), FailureReason.AUTHENTICATION, False)
        if failure is GitFailure.LOCAL:
            return RemoteEditions((), FailureReason.LOCAL_ERROR, False)
        return RemoteEditions((), FailureReason.UNREACHABLE, False)
    prefix = f"refs/tags/{dependency.document}{DOCUMENT_TAG_SEPARATOR}"
    editions: Set[str] = set()
    for line_ in output.splitlines():
        _, _, reference = line_.partition("\t")
        if not reference.startswith(prefix):
            continue
        edition = reference[len(prefix) :]
        if check_edition(edition, 1) is None:
            editions.add(edition)
    return RemoteEditions(tuple(sorted(editions)), None, False)


def _read_local_commit(
    service: EditionService, mirror: str, tag: str
) -> Optional[str]:
    try:
        return _find_commit(service, mirror, tag)
    except GitServiceError:
        return None


def _fetch_tag(
    mirror: str,
    upstream_url: str,
    tag: str,
    environment: Mapping[str, Optional[str]],
) -> None:
    name = f"refs/tags/{tag}"
    with _open_network_repository(mirror, environment) as repo:
        try:
            repo.git.fetch(
                "--quiet",
                "--no-tags",
                "--no-recurse-submodules",
                "--no-write-fetch-head",
                "--depth=1",
                upstream_url,
                f"+{name}:{name}",
            )
        except GitCommandError as error:
            raise _NetworkFailure(
                _classify_mirror_failure(mirror, str(error.stderr))
            ) from None


def _classify_mirror_failure(mirror: str, stderr: str) -> GitFailure:
    """
    The kind of a failure of "fetch" in the mirror.

    The messages of Git about a lock change with its version: a lock of a
    reference can end as "reference already exists". A lock file left in the
    mirror is the surer sign. The lock of the cache is held, so no other
    command works in this mirror: a file "*.lock" is an orphan, and the
    failure is LOCAL whatever Git said. This is for "fetch" only, the one
    command that writes in the mirror.
    """
    if _has_lock_file(mirror):
        return GitFailure.LOCAL
    return classify_git_failure(stderr)


def _has_lock_file(mirror: str) -> bool:
    """
    Whether a file "*.lock" is left under the ".git" folder of the mirror.

    The walk stays in the mirror and follows no link, the ".git" folder
    included: a link there is a mirror that this application did not make.
    """
    git_folder = os.path.join(mirror, ".git")
    if os.path.islink(git_folder):
        return False
    for _, _, names_ in os.walk(git_folder):
        if any(name_.endswith(".lock") for name_ in names_):
            return True
    return False


def _is_too_large(service: EditionService, mirror: str, commit: str) -> bool:
    repo = service.open_repository(mirror)
    try:
        output = str(repo.git.ls_tree("-r", "-l", "-z", commit))
    finally:
        repo.close()
    file_count = 0
    byte_count = 0
    for entry_ in output.split("\0"):
        if len(entry_) == 0:
            continue
        file_count += 1
        fields = entry_.partition("\t")[0].split()
        if len(fields) >= 4 and fields[3].isdigit():
            byte_count += int(fields[3])
    return (
        file_count > MAXIMUM_EDITION_FILES or byte_count > MAXIMUM_EDITION_BYTES
    )


def _delete_tags(
    service: EditionService, mirror: str, tags: Sequence[str]
) -> None:
    """
    Remove tags of the mirror, then what only they kept.
    """
    if not os.path.isdir(os.path.join(mirror, ".git")):
        return
    repo = service.open_repository(mirror)
    try:
        existing = {tag_.name for tag_ in repo.tags}
        found = [tag_ for tag_ in tags if tag_ in existing]
        for name_ in found:
            repo.git.update_ref("-d", f"refs/tags/{name_}")
        if len(found) > 0:
            repo.git.gc("--prune=now", "--quiet")
    finally:
        repo.close()


def _write_current(edition_path: str, commit: str) -> None:
    file_descriptor, temporary = tempfile.mkstemp(
        dir=edition_path, prefix=".current", suffix=".tmp"
    )
    try:
        with os.fdopen(file_descriptor, "w", encoding="ascii") as file_:
            file_.write(commit)
        os.replace(temporary, os.path.join(edition_path, CURRENT_FILE_NAME))
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def _remove_other_entries(folder: str, kept_names: Set[str]) -> None:
    for name_ in os.listdir(folder):
        if name_ not in kept_names:
            _remove_path(os.path.join(folder, name_))


def _remove_unlisted(folder: str, kept_names: Set[str]) -> None:
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name_ in names:
        if name_ not in kept_names:
            _remove_path(os.path.join(folder, name_))


def _remove_old_trees(cache_root: str, dependency: Dependency) -> None:
    edition_path = get_edition_path(cache_root, dependency)
    if not os.path.isdir(edition_path):
        return
    kept_names = {CURRENT_FILE_NAME}
    folder = find_edition_folder(cache_root, dependency)
    if folder is not None:
        kept_names.add(os.path.basename(folder))
    try:
        _remove_other_entries(edition_path, kept_names)
    except OSError as error:
        logger.warning("The cache of a dependency was not cleaned: %s.", error)


def _remove_unwanted_tags(
    backend: MirrorBackend, mirror: str, wanted_tags: Set[str]
) -> None:
    if not os.path.isdir(os.path.join(mirror, ".git")):
        return
    try:
        service = backend.create_service(mirror)
        repo = service.open_repository(mirror)
        try:
            unwanted = [
                tag_.name for tag_ in repo.tags if tag_.name not in wanted_tags
            ]
        finally:
            repo.close()
        _delete_tags(service, mirror, unwanted)
    except (OSError, GitError, GitServiceError) as error:
        logger.warning("A mirror of the cache was not cleaned: %s.", error)


def _remove_path(path: str) -> None:
    """
    Remove a file, a link or a folder, if there is one. Never raises.
    """
    try:
        if os.path.islink(path) or os.path.isfile(path):
            os.unlink(path)
            return
        if not os.path.isdir(path):
            return
        try:
            shutil.rmtree(path)
        except OSError:
            # The files of Git are read-only on some systems.
            for root_, folders_, files_ in os.walk(path):
                for name_ in [*folders_, *files_]:
                    try:
                        os.chmod(os.path.join(root_, name_), 0o700)
                    except OSError:
                        pass
            shutil.rmtree(path, ignore_errors=True)
    except OSError:
        pass
