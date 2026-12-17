"""
The fetch of the editions of the dependencies, in the desktop application.

The Git service of a mirror is the one of the desktop (DesktopGitService, with
its write_version_tree) and its token is the one of the session. This is the
only module of the dependencies that imports the desktop: the web server and
the reading of the dependencies do not.
"""

import os
from pathlib import Path
from typing import Dict, Optional, Tuple

from strictdoc.features.dependencies.edition_fetch import (
    DependencyFetch,
    EditionService,
    append_config_entries,
    fetch_dependencies,
    get_isolation_entries,
)
from strictdoc.features.dependencies.edition_updates import (
    DependencyRefresh,
    refresh_dependencies,
)
from strictdoc.features.dependencies.locations import (
    get_dependency_cache_root,
)
from strictdoc.features.dependencies.upstream_source import (
    UpstreamSource,
    find_own_project,
)
from strictdoc.features.desktop.catalog_cache import (
    CachedCatalog,
    CatalogCache,
)
from strictdoc.features.desktop.git_access import (
    DesktopGitService,
    GitAccess,
)
from strictdoc.features.desktop.gitlab_client import is_same_gitlab
from strictdoc.features.desktop.paths import get_project_output_dir
from strictdoc.features.desktop.settings import DesktopSettings, load_settings


class DesktopMirrorBackend:
    """
    The mirrors of the desktop: the token is the one of the session.
    """

    def __init__(self, git_access: GitAccess, cache_root: str) -> None:
        self._git_access: GitAccess = git_access
        self._mirror_access: GitAccess = _MirrorGitAccess(
            git_access, cache_root
        )

    def create_service(self, mirror_path: str) -> EditionService:
        return DesktopGitService(mirror_path, self._mirror_access)

    def get_local_environment(self) -> Dict[str, str]:
        return self._mirror_access.build_environment(is_network=False)

    def get_network_environment(self) -> Optional[Dict[str, Optional[str]]]:
        if self._git_access.get_access_token() is None:
            return None
        # The configuration of the system and the profile of the application
        # stay in effect, for the proxy and the certificates of the company.
        environment: Dict[str, Optional[str]] = dict(
            self._mirror_access.build_environment(is_network=True)
        )
        return environment


def fetch_desktop_dependencies(
    project_root: str,
    git_access: GitAccess,
    settings: DesktopSettings,
    *,
    own_project: Optional[str] = None,
    cache_root: Optional[str] = None,
) -> DependencyFetch:
    """
    Fetch the dependencies of a project of the desktop.

    The cache is in the output folder of the project, in the profile of the
    user, not in the clone. The GitLab and the root of the projects are the ones
    of the settings.
    """
    if cache_root is None:
        cache_root = get_dependency_cache_root(
            str(get_project_output_dir(project_root))
        )
    return fetch_dependencies(
        DesktopMirrorBackend(git_access, cache_root),
        project_root,
        server_url=settings.gitlab_url,
        projects_root=settings.gitlab_projects_root,
        cache_root=cache_root,
        own_project=own_project,
    )


def refresh_desktop_dependencies(
    project_root: str,
    git_access: GitAccess,
    settings: DesktopSettings,
    *,
    own_project: Optional[str] = None,
    cache_root: Optional[str] = None,
) -> DependencyRefresh:
    """
    Look for the new editions of the dependencies of a project of the desktop,
    fetch the editions that are followed and clean the cache.

    The cache, the GitLab and the root of the projects are the ones of
    fetch_desktop_dependencies.
    """
    if cache_root is None:
        cache_root = get_dependency_cache_root(
            str(get_project_output_dir(project_root))
        )
    return refresh_dependencies(
        DesktopMirrorBackend(git_access, cache_root),
        project_root,
        server_url=settings.gitlab_url,
        projects_root=settings.gitlab_projects_root,
        cache_root=cache_root,
        own_project=own_project,
    )


def create_desktop_source(
    project_root: str,
    cache_root: str,
    git_access: GitAccess,
    origin_url: Optional[str],
    *,
    settings_path: Optional[Path] = None,
    catalog_cache: Optional[CatalogCache] = None,
) -> UpstreamSource:
    """
    The source of the screen of the dependencies, on the desktop.

    The server and the root of the projects are the ones of the settings. The
    projects that the user may choose from are the ones of the last known
    catalog (kept even when it is old), when it is the catalog of the same
    server and the same root, without the project that is open. Without such a
    catalog the path is typed.
    """
    settings = load_settings(settings_path)
    catalog = (
        catalog_cache if catalog_cache is not None else CatalogCache()
    ).load()
    if catalog is not None and not _is_catalog_of(catalog, settings):
        catalog = None
    own_project: Optional[str] = None
    if catalog is not None:
        own_project = _find_catalog_project_of(catalog, settings, project_root)
    if own_project is None:
        own_project = find_own_project(
            origin_url, settings.gitlab_url, settings.gitlab_projects_root
        )
    known_projects: Optional[Tuple[str, ...]] = None
    if catalog is not None:
        known_projects = tuple(
            sorted(
                {
                    project_.display_path
                    for project_ in catalog.projects
                    if own_project is None
                    or project_.display_path.casefold()
                    != own_project.strip("/").casefold()
                },
                key=lambda path_: (path_.casefold(), path_),
            )
        )
    return UpstreamSource(
        backend=DesktopMirrorBackend(git_access, cache_root),
        server_url=settings.gitlab_url,
        projects_root=settings.gitlab_projects_root,
        cache_root=cache_root,
        own_project=own_project,
        known_projects=known_projects,
    )


class _MirrorGitAccess(GitAccess):
    """
    The Git access of the application, isolated for the mirrors.

    Every command gets the isolation of the mirrors on top of what the
    wrapped access gives. The token and the profile are those of the wrapped
    access.
    """

    def __init__(self, git_access: GitAccess, cache_root: str) -> None:
        super().__init__()
        self._wrapped: GitAccess = git_access
        self._cache_root: str = cache_root

    def get_access_token(self) -> Optional[str]:
        return self._wrapped.get_access_token()

    def build_environment(
        self,
        *,
        is_network: bool = True,
        credentials: Optional[Tuple[str, Optional[str]]] = None,
    ) -> Dict[str, str]:
        environment = self._wrapped.build_environment(
            is_network=is_network, credentials=credentials
        )
        entries, variables = get_isolation_entries(
            self._cache_root, is_network=is_network
        )
        for name_, value_ in variables.items():
            if value_ is not None:
                environment[name_] = value_
        return append_config_entries(environment, entries)


def _is_catalog_of(catalog: CachedCatalog, settings: DesktopSettings) -> bool:
    return is_same_gitlab(
        catalog.gitlab_url, settings.gitlab_url
    ) and catalog.projects_root.strip(
        "/"
    ) == settings.gitlab_projects_root.strip("/")


def _find_catalog_project_of(
    catalog: CachedCatalog, settings: DesktopSettings, project_root: str
) -> Optional[str]:
    """
    The path of the project that the settings keep in the folder of the open
    project, or None.
    """
    real_root = os.path.realpath(project_root)
    for project_ in catalog.projects:
        folder = settings.project_folders.get(project_.identifier)
        if folder is not None and os.path.realpath(folder) == real_root:
            return project_.display_path
    return None
