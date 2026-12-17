"""
Where the screen of the dependencies finds the upstream projects.

The screen never takes an address: the administrator names a project by its
path under the root of the projects, and the address is built here from the
server of the settings (get_upstream_url). The web server takes the server and
the root from the Git configuration of the project (decision 5 of the lot E7:
the root is group_path). The desktop gives its own source, that reads the
settings and the last known catalog of the user: it puts a function in
application.state under the name SOURCE_STATE_NAME (see
features/desktop/local_server.py). This module imports nothing of the desktop.
"""

import os
from dataclasses import dataclass
from typing import Any, Callable, Optional, Tuple
from urllib.parse import urlsplit

from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.dependencies.dependency_file import (
    DependencyError,
    check_project,
)
from strictdoc.features.dependencies.edition_fetch import (
    MirrorBackend,
    WebMirrorBackend,
)
from strictdoc.features.dependencies.locations import (
    get_dependency_cache_root,
    get_upstream_url,
)
from strictdoc.features.git_config.committer import GitCommitter
from strictdoc.features.git_config.config import GitConfig

SOURCE_STATE_NAME = "dependency_source"
_HTTP_SCHEMES = ("http", "https")
_GIT_SUFFIX = ".git"


@dataclass(frozen=True)
class UpstreamSource:
    """
    What the screen needs to reach the upstream projects.

    known_projects is the list of the projects that the user may choose from
    (the desktop knows its catalog), or None when the path is typed (the web
    has no catalog).
    """

    backend: MirrorBackend
    server_url: str
    projects_root: str
    cache_root: str
    # The path of this project under the root, None when it is not known.
    own_project: Optional[str]
    known_projects: Optional[Tuple[str, ...]]

    def get_url(self, project: str, number: int = 1) -> Optional[str]:
        """
        The address of the project, or None when the server or the root of the
        settings, or the path, cannot give one.
        """
        try:
            return get_upstream_url(
                self.server_url, self.projects_root, project, number=number
            )
        except DependencyError:
            return None


def get_upstream_source(
    request: Any,
    project_config: ProjectConfig,
    committer: Optional[GitCommitter],
) -> Optional[UpstreamSource]:
    """
    The source of the project of the request, or None when this server cannot
    manage the dependencies.

    The desktop puts a function in the state of the application. A desktop
    project without it never falls back on the environment of the web server.
    """
    provider: Optional[Callable[[], Optional[UpstreamSource]]] = getattr(
        request.app.state, SOURCE_STATE_NAME, None
    )
    if provider is not None:
        return provider()
    if project_config.auth_mode == "desktop":
        return None
    return create_web_source(project_config, committer)


def create_web_source(
    project_config: ProjectConfig, committer: Optional[GitCommitter]
) -> UpstreamSource:
    """
    The source of the web server: the server and the root of the projects are
    the ones of the Git configuration, the token is the variable that it names.
    """
    cache_root = get_dependency_cache_root(
        os.path.abspath(project_config.output_dir)
    )
    git_config = project_config.git
    if git_config is None:
        return UpstreamSource(
            backend=WebMirrorBackend(GitConfig(gitlab_url=""), cache_root),
            server_url="",
            projects_root="",
            cache_root=cache_root,
            own_project=None,
            known_projects=None,
        )
    return UpstreamSource(
        backend=WebMirrorBackend(git_config, cache_root),
        server_url=git_config.gitlab_url,
        projects_root=git_config.group_path,
        cache_root=cache_root,
        own_project=find_own_project(
            read_origin_url(committer),
            git_config.gitlab_url,
            git_config.group_path,
        ),
        known_projects=None,
    )


def read_origin_url(committer: Optional[GitCommitter]) -> Optional[str]:
    """
    The address that the repository of the project was cloned from, or None.

    The address can hold a user name: it is read to find the path of the
    project and is never shown or logged. Nothing is logged here.
    """
    if committer is None:
        return None
    # repository_root of the Git service never ends for a folder that is gone.
    if not os.path.isdir(committer.service.project_root):
        return None
    try:
        url = committer.service.remote_url(committer.service.project_root)
    except Exception:  # noqa: BLE001
        return None
    return url if len(url) > 0 else None


def find_own_project(
    origin_url: Optional[str], server_url: str, projects_root: str
) -> Optional[str]:
    """
    The path of this project under the root of the projects, read from the
    address of its repository: <server>/<root>/<path>.git on the same host.

    None for any other form (a local folder, another host or another root, a
    path that is not valid).
    """
    if origin_url is None or len(origin_url.strip()) == 0:
        return None
    try:
        origin = urlsplit(origin_url.strip())
        server = urlsplit(server_url.strip())
        origin_host = (origin.scheme.lower(), origin.hostname, origin.port)
        server_host = (server.scheme.lower(), server.hostname, server.port)
    except ValueError:
        return None
    if (
        origin_host[0] not in _HTTP_SCHEMES
        or origin_host[1] is None
        or origin_host != server_host
    ):
        return None
    path = origin.path.rstrip("/")
    if path.lower().endswith(_GIT_SUFFIX):
        path = path[: -len(_GIT_SUFFIX)]
    path = path.strip("/")
    prefix = "/".join(
        segment_
        for segment_ in (server.path.strip("/"), projects_root.strip("/"))
        if len(segment_) > 0
    )
    if len(prefix) > 0:
        if not path.casefold().startswith(prefix.casefold() + "/"):
            return None
        path = path[len(prefix) + 1 :]
    if check_project(path, 1) is not None:
        return None
    return path
