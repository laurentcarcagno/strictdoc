"""
The last known catalog of the projects, kept in the cache folder of the user.

The home screen reads the catalog of GitLab at most once in five minutes: the
list is in the file catalog.json of the cache folder, with the user it was
read for and the date. The button "Refresh", a sign-in and a launch make the
next reading ask the server again. A sign-out deletes the file.

When the server cannot be reached (the network is down, the access token has
ended and the renewal fails for lack of network, an HTTP 5xx), the last known
list is used, with the role that it gave: a project that is already on the
computer opens. A renewal that the server refuses ends the session instead.
No list is served, fresh or last known, without a Keycloak session of the same
user in the keyring: if Keycloak refuses the session, the sign-in is asked.

The file holds the projects, the role of each, the name and the commit address
of the user, and the date. It holds no token and no other secret.

The role of each project comes from the Keycloak groups of the user, and a
project that no group names is not in the list (apply_group_roles). A file of
version 1 holds the roles that came from the access level of GitLab: it is
ignored, so it is not served offline either. The next reading online writes a
file of version 2.
"""

import json
import logging
import os
import tempfile
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from strictdoc.features.desktop.commit_author import get_commit_email
from strictdoc.features.desktop.gitlab_client import (
    create_catalog_client,
    is_same_gitlab,
)
from strictdoc.features.desktop.oauth_gitlab import GitLabUser
from strictdoc.features.desktop.oidc_keycloak import (
    get_token_groups,
    is_keycloak_configured,
    is_same_keycloak,
    is_same_user,
)
from strictdoc.features.desktop.paths import get_cache_dir
from strictdoc.features.desktop.settings import DesktopSettings
from strictdoc.features.desktop.token_store import SignInStatus, TokenKeeper
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.project_catalog.catalog import (
    CatalogError,
    CatalogProject,
    CatalogRole,
    CatalogUnreachableError,
    DesktopIdentity,
)
from strictdoc.features.project_catalog.registry import (
    GITLAB_PROVIDER_NAME,
    create_catalog,
)
from strictdoc.features.roles.role_service import (
    GroupRoleService,
    RoleService,
)
from strictdoc.helpers.file_system import file_open_read_utf8

logger = logging.getLogger(__name__)

CATALOG_CACHE_FILE_NAME = "catalog.json"
CATALOG_CACHE_SECONDS = 300.0

_CACHE_VERSION = 2


@dataclass(frozen=True)
class CachedCatalog:
    gitlab_url: str
    projects_root: str
    username: str
    display_name: str
    email: str
    # Seconds, as time.time() gives them.
    saved_at: float
    projects: Tuple[CatalogProject, ...]


@dataclass(frozen=True)
class CatalogReading:
    """What the catalog gave: the projects, or the error to show."""

    projects: List[CatalogProject]
    error: Optional[str] = None
    is_sign_in_required: bool = False
    # True only for the last known list, used because the server is out of
    # reach.
    is_last_known: bool = False
    saved_at: Optional[float] = None


class CatalogCache:
    def __init__(
        self,
        path: Optional[Path] = None,
        *,
        clock: Callable[[], float] = time.time,
        max_age_seconds: float = CATALOG_CACHE_SECONDS,
    ) -> None:
        self.path: Path = (
            path
            if path is not None
            else get_cache_dir() / CATALOG_CACHE_FILE_NAME
        )
        self._clock: Callable[[], float] = clock
        self._max_age_seconds: float = max_age_seconds
        # The routes of the home screen run in several threads.
        self._lock: threading.Lock = threading.Lock()
        self._is_expired: bool = False
        # Counts the end of a session and the requests for a new reading. A
        # reading that began before such a change does not write its result.
        self._generation: int = 0

    @property
    def generation(self) -> int:
        with self._lock:
            return self._generation

    def now(self) -> float:
        return self._clock()

    def load(self) -> Optional[CachedCatalog]:
        """
        The cached catalog. None when there is none, or when the file is
        damaged or is not of this version: the content never raises.
        """
        with self._lock:
            try:
                with file_open_read_utf8(str(self.path)) as file_:
                    content = json.load(file_)
            except FileNotFoundError:
                return None
            except OSError as exception_:
                logger.warning(
                    "The cache of the catalog cannot be read (%s).",
                    type(exception_).__name__,
                )
                return None
            except ValueError:
                return None
        return _parse_content(content)

    def save(
        self, entry: CachedCatalog, *, generation: Optional[int] = None
    ) -> None:
        """
        Write the file atomically: the content goes to a temporary file in the
        same folder, then replaces the file. A failure is logged and does not
        stop the home screen. The next reading asks the server again if the
        date is not fresh.

        With a generation (the one that the cache had when the reading began),
        nothing is written if a session ended or a new reading was asked since:
        the list would be an old one, and it would cancel that request.
        """
        content = json.dumps(_to_content(entry), indent=2) + "\n"
        with self._lock:
            if generation is not None and generation != self._generation:
                return
            self._is_expired = False
            try:
                self._write(content)
            except OSError as exception_:
                logger.warning(
                    "The cache of the catalog was not written (%s).",
                    type(exception_).__name__,
                )

    def expire(self) -> None:
        """The next reading asks the server. The file stays, as a fallback."""
        with self._lock:
            self._is_expired = True
            self._generation += 1

    def clear(self) -> None:
        """Forget the list: the next reading asks the server, the file goes."""
        with self._lock:
            self._is_expired = True
            self._generation += 1
            try:
                if self.path.exists():
                    self.path.unlink()
            except OSError as exception_:
                logger.warning(
                    "The cache of the catalog was not deleted (%s).",
                    type(exception_).__name__,
                )

    def is_fresh(self, entry: CachedCatalog) -> bool:
        """
        True when the entry is less than the maximal age old and no one asked
        for a new reading. A date in the future (the clock went back) is not
        fresh.
        """
        with self._lock:
            if self._is_expired:
                return False
        age_seconds = self._clock() - entry.saved_at
        return 0 <= age_seconds < self._max_age_seconds

    def _write(self, content: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        file_descriptor, temporary_name = tempfile.mkstemp(
            dir=self.path.parent, prefix=self.path.name + ".", suffix=".tmp"
        )
        try:
            with os.fdopen(file_descriptor, "w", encoding="utf-8") as file_:
                file_.write(content)
                file_.flush()
                os.fsync(file_.fileno())
            os.replace(temporary_name, self.path)
        except BaseException:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)
            raise


def list_catalog(
    settings: DesktopSettings,
    gitlab_client: Optional[Any],
    identity: DesktopIdentity,
) -> CatalogReading:
    """Read the catalog of the settings, with no cache."""
    try:
        projects = create_catalog(settings, gitlab_client).list_projects(
            identity
        )
    except CatalogError as exception_:
        return CatalogReading([], error=str(exception_))
    return CatalogReading(projects)


def read_catalog(
    settings: DesktopSettings,
    *,
    keeper: TokenKeeper,
    keycloak: TokenKeeper,
    cache: CatalogCache,
    identity: DesktopIdentity,
    is_cache_used: bool,
) -> CatalogReading:
    """
    Read the catalog of the settings. With the GitLab catalog, a cache that is
    fresh and belongs to the signed-in user answers when is_cache_used is True,
    if the Keycloak session of the same user is there.
    Otherwise the server is asked, and a success replaces the cache. A server
    that cannot be reached gives the last known list of the same user. A
    refusal of the server gives the error, never the old list. The same goes
    for a renewal of the token that the server refuses: the session is over.

    The projects are the ones that GitLab lists and that a Keycloak group of
    the user names; the role is the one of the groups. It takes the sign-in to
    GitLab and the sign-in to Keycloak, of the same user.
    """
    if settings.catalog_provider != GITLAB_PROVIDER_NAME:
        return list_catalog(settings, None, identity)
    session = keeper.session
    if session is None or not is_same_gitlab(
        keeper.gitlab_url, settings.gitlab_url
    ):
        return CatalogReading([], is_sign_in_required=True)
    if not _is_keycloak_session_kept(settings, session.user, keycloak):
        return CatalogReading([], is_sign_in_required=True)
    generation = cache.generation
    entry = cache.load()
    if entry is not None and not _is_entry_of_session(
        entry, settings, keeper.gitlab_url, session.user.username
    ):
        entry = None
    if is_cache_used and entry is not None and cache.is_fresh(entry):
        return CatalogReading(list(entry.projects))
    client = create_catalog_client(settings, keeper)
    if client is None:
        if keeper.status is not SignInStatus.OFFLINE:
            # The server refused the renewal: the session has ended.
            return CatalogReading([], is_sign_in_required=True)
        # The access token has ended and the renewal found no network. The
        # last list serves only while Keycloak keeps the session: if it
        # refuses the renewal, the sign-in is asked.
        keycloak.get_access_token()
        if not _is_keycloak_session_kept(settings, session.user, keycloak):
            return CatalogReading([], is_sign_in_required=True)
        return _read_last_known(
            entry,
            gettext(
                "You are offline and the list of your projects was never "
                "read on this computer."
            ),
        )
    keycloak_token = keycloak.get_access_token()
    if keycloak_token is None:
        if keycloak.status is not SignInStatus.OFFLINE:
            # Keycloak refused the renewal: the session has ended.
            return CatalogReading([], is_sign_in_required=True)
        return _read_last_known(entry, _get_never_read_text())
    try:
        projects = apply_group_roles(
            create_catalog(settings, client).list_projects(identity),
            get_token_groups(keycloak_token),
        )
    except CatalogUnreachableError:
        return _read_last_known(entry, _get_never_read_text())
    except CatalogError as exception_:
        return CatalogReading([], error=str(exception_))
    cache.save(
        CachedCatalog(
            gitlab_url=keeper.gitlab_url,
            projects_root=settings.gitlab_projects_root.strip("/"),
            username=session.user.username,
            display_name=session.user.display_name,
            email=get_commit_email(session.user, keeper.gitlab_url),
            saved_at=cache.now(),
            projects=tuple(projects),
        ),
        generation=generation,
    )
    return CatalogReading(projects)


def apply_group_roles(
    projects: Sequence[CatalogProject],
    groups: Sequence[str],
    role_service: Optional[RoleService] = None,
) -> List[CatalogProject]:
    """
    Give each project the role that the groups of the user give on it, and
    drop the projects that no group names. The order is kept. The case of the
    path is not compared.
    """
    service: RoleService = (
        role_service if role_service is not None else GroupRoleService()
    )
    listed_projects: List[CatalogProject] = []
    for project_ in projects:
        role = service.get_project_role(groups, project_.display_path)
        if role is not None:
            listed_projects.append(replace(project_, role=CatalogRole(role)))
    return listed_projects


def _is_keycloak_session_kept(
    settings: DesktopSettings, gitlab_user: GitLabUser, keycloak: TokenKeeper
) -> bool:
    """
    True when Keycloak is configured and holds a session of the user of
    GitLab. No list is served without it, fresh or last known.
    """
    if not is_keycloak_configured(settings):
        return False
    keycloak_session = keycloak.session
    return (
        keycloak_session is not None
        and is_same_keycloak(keycloak.gitlab_url, settings.keycloak_url)
        and is_same_user(gitlab_user, keycloak_session.user)
    )


def _get_never_read_text() -> str:
    return gettext(
        "The server cannot be reached and the list of your projects "
        "was never read on this computer."
    )


def _is_entry_of_session(
    entry: CachedCatalog,
    settings: DesktopSettings,
    session_gitlab_url: str,
    username: str,
) -> bool:
    """The cache serves the user, the GitLab and the group it was read for."""
    return (
        entry.username == username
        and is_same_gitlab(entry.gitlab_url, session_gitlab_url)
        and entry.projects_root.strip("/")
        == settings.gitlab_projects_root.strip("/")
    )


def _read_last_known(
    entry: Optional[CachedCatalog], error: str
) -> CatalogReading:
    if entry is None:
        return CatalogReading([], error=error)
    return CatalogReading(
        list(entry.projects), is_last_known=True, saved_at=entry.saved_at
    )


def _to_content(entry: CachedCatalog) -> Dict[str, Any]:
    return {
        "version": _CACHE_VERSION,
        "gitlab_url": entry.gitlab_url,
        "projects_root": entry.projects_root,
        "username": entry.username,
        "display_name": entry.display_name,
        "email": entry.email,
        "saved_at": entry.saved_at,
        "projects": [
            {
                "identifier": project_.identifier,
                "title": project_.title,
                "display_path": project_.display_path,
                "description": project_.description,
                "clone_url": project_.clone_url,
                "role": project_.role.value,
            }
            for project_ in entry.projects
        ],
    }


def _parse_content(content: Any) -> Optional[CachedCatalog]:
    """The entry that the content describes, None when it is not valid."""
    if not isinstance(content, dict) or content.get("version") != (
        _CACHE_VERSION
    ):
        return None
    try:
        projects = tuple(
            CatalogProject(
                identifier=str(project_["identifier"]),
                title=str(project_["title"]),
                display_path=str(project_["display_path"]),
                description=str(project_["description"]),
                clone_url=str(project_["clone_url"]),
                role=CatalogRole(project_["role"]),
            )
            for project_ in content["projects"]
        )
        saved_at = content["saved_at"]
        if isinstance(saved_at, bool) or not isinstance(saved_at, (int, float)):
            return None
        return CachedCatalog(
            gitlab_url=str(content["gitlab_url"]),
            projects_root=str(content["projects_root"]),
            username=str(content["username"]),
            display_name=str(content["display_name"]),
            email=str(content["email"]),
            saved_at=float(saved_at),
            projects=projects,
        )
    except (KeyError, TypeError, ValueError):
        return None
