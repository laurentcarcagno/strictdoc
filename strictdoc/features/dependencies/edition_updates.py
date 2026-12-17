"""
The search for the new editions of the dependencies.

For each dependency of strictdoc_dependencies.json, the search asks the
upstream project for its editions of the followed document (the tags
<UID>/<edition>). The highest major edition above the followed one is a
proposal: it is fetched into the cache at once, so that the banner counts the
changes and the move to it needs no network, and it is noted in the file of
the proposals (update_state.py). A draft never makes a proposal.

The search is the only place that opens a connection to look for a new
edition. The traceability index and the screens read the file of the
proposals and the cache, never the network. Without a network, a token or a
server, the last proposal stays and nothing is removed. This module imports
nothing of the desktop application.
"""

import logging
import os
import stat
from dataclasses import dataclass, replace
from enum import Enum
from typing import List, Optional, Tuple

from strictdoc.features.dependencies.dependency_file import (
    Dependency,
    DependencyError,
    DependencyLoad,
    get_shown_value,
    load_dependencies,
)
from strictdoc.features.dependencies.edition_fetch import (
    MAXIMUM_EDITION_BYTES,
    MAXIMUM_EDITION_FILES,
    DependencyFetch,
    EditionStatus,
    FailureReason,
    MirrorBackend,
    RemoteEditions,
    WebMirrorBackend,
    fetch_dependencies,
    fetch_edition,
    get_cache_lock,
    list_remote_editions,
)
from strictdoc.features.dependencies.locations import (
    find_edition_folder,
    get_dependency_cache_root,
    get_upstream_url,
)
from strictdoc.features.dependencies.update_state import (
    EditionUpdate,
    find_next_major,
    get_edition_updates_path,
    read_edition_updates,
    write_edition_updates,
)
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.i18n.i18n import gettext
from strictdoc.helpers.file_system import file_open_read_bytes

logger = logging.getLogger(__name__)

_MAXIMUM_STATE_BYTES = 1024 * 1024


class CheckFailure(Enum):
    """
    Why the search for the new editions of a dependency did not take place.
    """

    # The server did not answer, or the cache could not be used.
    UNREACHABLE = "unreachable"
    # No token, a token that is refused, or no right on the project.
    REFUSED = "refused"
    # The settings give no valid server address.
    NO_SERVER = "no_server"


@dataclass(frozen=True)
class EditionCheckFailure:
    dependency: Dependency
    failure: CheckFailure

    @property
    def message(self) -> str:
        """
        The text for the user, in the language of the moment.
        """
        values = {
            "alias": get_shown_value(self.dependency.alias),
            "project": get_shown_value(self.dependency.project),
        }
        if self.failure is CheckFailure.UNREACHABLE:
            template = gettext(
                "The server of the project %(project)s does not answer: no "
                "new edition of %(alias)s was looked for."
            )
        elif self.failure is CheckFailure.REFUSED:
            template = gettext(
                "The access to the project %(project)s was refused: no new "
                "edition of %(alias)s was looked for."
            )
        else:
            template = gettext(
                "No valid server address is set: no new edition of "
                "%(alias)s was looked for."
            )
        return template % values


@dataclass(frozen=True)
class EditionFetchFailure:
    """
    A new edition that the server has, and that could not be fetched: it is
    not offered. The dependency is the one with the new edition.
    """

    dependency: Dependency
    status: EditionStatus

    @property
    def message(self) -> str:
        """
        The text for the user, in the language of the moment.
        """
        values = {
            "alias": get_shown_value(self.dependency.alias),
            "uid": get_shown_value(self.dependency.document),
            "edition": get_shown_value(self.dependency.edition),
            "size": str(MAXIMUM_EDITION_BYTES // (1024 * 1024)),
            "count": str(MAXIMUM_EDITION_FILES),
        }
        if self.status is EditionStatus.TOO_LARGE:
            template = gettext(
                "The new edition %(edition)s of %(uid)s is larger than "
                "%(size)s megabytes or %(count)s files: it is not offered "
                "for the dependency %(alias)s."
            )
        else:
            template = gettext(
                "The new edition %(edition)s of %(uid)s could not be "
                "fetched: it is not offered for the dependency %(alias)s."
            )
        return template % values


@dataclass(frozen=True)
class EditionCheck:
    # The proposals that stand after the search, in the order of the file.
    updates: Tuple[EditionUpdate, ...]
    failures: Tuple[EditionCheckFailure, ...]
    # True when a server did not answer: the following ones were not asked.
    is_offline: bool
    # The new editions that were found and could not be fetched.
    fetch_failures: Tuple[EditionFetchFailure, ...] = ()


@dataclass(frozen=True)
class DependencyRefresh:
    load: DependencyLoad
    # None when no search was made (an invalid or an absent file).
    check: Optional[EditionCheck]
    fetch: DependencyFetch
    # True when the cache or the file of the proposals changed.
    has_changed: bool

    @property
    def messages(self) -> Tuple[str, ...]:
        """
        What the user should read: the searches that did not take place, then
        the editions that could not be fetched. No empty text.
        """
        texts: List[str] = []
        if self.check is not None:
            texts.extend(failure_.message for failure_ in self.check.failures)
            texts.extend(
                failure_.message for failure_ in self.check.fetch_failures
            )
        texts.extend(result_.message for result_ in self.fetch.results)
        return tuple(text_ for text_ in texts if len(text_) > 0)


def check_new_editions(
    backend: MirrorBackend,
    load: DependencyLoad,
    *,
    server_url: str,
    projects_root: str,
    cache_root: str,
) -> EditionCheck:
    """
    Look for a new major edition of every dependency and note the proposals.

    A new edition is fetched into the cache at once, and noted when its tree
    is there. When the list of editions cannot be had, the proposal of before
    stays if its tree is still in the cache; when the new edition cannot be
    fetched, there is no proposal. Never raises.
    """
    dependencies = load.dependencies.dependencies
    earlier = read_edition_updates(cache_root, dependencies)
    updates: List[EditionUpdate] = []
    failures: List[EditionCheckFailure] = []
    fetch_failures: List[EditionFetchFailure] = []
    is_offline = False
    for number_, dependency_ in enumerate(dependencies, start=1):
        try:
            upstream_url: Optional[str] = get_upstream_url(
                server_url, projects_root, dependency_.project, number=number_
            )
        except DependencyError:
            upstream_url = None
        remote = list_remote_editions(
            backend,
            dependency_,
            upstream_url=upstream_url,
            cache_root=cache_root,
            is_offline=is_offline,
        )
        failure = _get_failure(remote)
        if failure is not None:
            failures.append(EditionCheckFailure(dependency_, failure))
            if remote.failure is FailureReason.UNREACHABLE:
                # The next ones do not wait for the same time limit.
                is_offline = True
            kept = _find_kept_update(earlier, dependency_, cache_root)
            if kept is not None:
                updates.append(kept)
            continue
        next_edition = find_next_major(dependency_.edition, remote.editions)
        if next_edition is None:
            continue
        candidate = replace(dependency_, edition=next_edition)
        result = fetch_edition(
            backend,
            candidate,
            upstream_url=upstream_url,
            cache_root=cache_root,
            is_offline=is_offline,
        )
        if result.reason is FailureReason.UNREACHABLE:
            is_offline = True
        if find_edition_folder(cache_root, candidate) is not None:
            updates.append(EditionUpdate(dependency_, next_edition))
        else:
            fetch_failures.append(EditionFetchFailure(candidate, result.status))
    _write_updates(cache_root, updates)
    return EditionCheck(
        tuple(updates), tuple(failures), is_offline, tuple(fetch_failures)
    )


def refresh_dependencies(
    backend: MirrorBackend,
    project_root: str,
    *,
    server_url: str,
    projects_root: str,
    cache_root: str,
    own_project: Optional[str] = None,
) -> DependencyRefresh:
    """
    Look for the new editions, then fetch the followed ones and clean the
    cache. This is what the opening, the synchronization of a project and the
    request of a user call.

    An invalid file gives no connection and writes nothing (the user may be
    solving a conflict of the file). An absent file removes the whole cache of
    the dependencies, the file of the proposals with it. has_changed tells
    whether the project has to read its dependencies again.
    """
    load = load_dependencies(project_root, own_project=own_project)
    if not load.is_valid:
        return DependencyRefresh(
            load, None, DependencyFetch(load, (), False), False
        )
    before = _take_snapshot(cache_root, load)
    check: Optional[EditionCheck] = None
    if load.exists:
        check = check_new_editions(
            backend,
            load,
            server_url=server_url,
            projects_root=projects_root,
            cache_root=cache_root,
        )
    fetch = fetch_dependencies(
        backend,
        project_root,
        server_url=server_url,
        projects_root=projects_root,
        cache_root=cache_root,
        own_project=own_project,
        is_offline=check.is_offline if check is not None else False,
    )
    after = _take_snapshot(cache_root, fetch.load)
    return DependencyRefresh(load, check, fetch, before != after)


def refresh_web_dependencies(
    project_root: str, output_dir: str, git_config: Optional[GitConfig]
) -> DependencyRefresh:
    """
    The same for a project of the web server.

    The GitLab is the one of the Git configuration and the root of the projects
    is its group_path, as for fetch_web_dependencies. Without a Git
    configuration nothing is asked and the last extractions stay.
    """
    cache_root = get_dependency_cache_root(output_dir)
    if git_config is None:
        return refresh_dependencies(
            WebMirrorBackend(GitConfig(gitlab_url=""), cache_root),
            project_root,
            server_url="",
            projects_root="",
            cache_root=cache_root,
        )
    return refresh_dependencies(
        WebMirrorBackend(git_config, cache_root),
        project_root,
        server_url=git_config.gitlab_url,
        projects_root=git_config.group_path,
        cache_root=cache_root,
    )


def _get_failure(remote: RemoteEditions) -> Optional[CheckFailure]:
    if remote.is_denied:
        return CheckFailure.REFUSED
    if remote.failure is None:
        return None
    if remote.failure in (FailureReason.NO_TOKEN, FailureReason.AUTHENTICATION):
        return CheckFailure.REFUSED
    if remote.failure is FailureReason.NO_SERVER:
        return CheckFailure.NO_SERVER
    return CheckFailure.UNREACHABLE


def _find_kept_update(
    earlier: Tuple[EditionUpdate, ...], dependency: Dependency, cache_root: str
) -> Optional[EditionUpdate]:
    """
    The proposal of before for the dependency, when it still holds: it follows
    the same edition and its tree is in the cache.
    """
    for update_ in earlier:
        if (
            update_.dependency == dependency
            and find_edition_folder(cache_root, update_.candidate) is not None
        ):
            return update_
    return None


def _write_updates(cache_root: str, updates: List[EditionUpdate]) -> None:
    try:
        with get_cache_lock(cache_root):
            write_edition_updates(cache_root, updates)
    except OSError as error:
        logger.warning("The new editions were not noted: %s.", error)


def _take_snapshot(
    cache_root: str, load: DependencyLoad
) -> Tuple[Tuple[Optional[str], ...], Optional[bytes]]:
    """
    What the project reads from the cache: the tree of each dependency and the
    file of the proposals.
    """
    folders = tuple(
        find_edition_folder(cache_root, dependency_)
        for dependency_ in load.dependencies.dependencies
    )
    return folders, _read_state_bytes(cache_root)


def _read_state_bytes(cache_root: str) -> Optional[bytes]:
    path = get_edition_updates_path(cache_root)
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
        with file_open_read_bytes(path) as file_:
            return file_.read(_MAXIMUM_STATE_BYTES)
    except OSError:
        return None
