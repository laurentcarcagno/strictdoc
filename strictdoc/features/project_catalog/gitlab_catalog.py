"""
The catalog of the projects of a GitLab group.

The catalog receives a python-gitlab client that is already authenticated, so
the GitLab queries run with the rights of the user. It lists the projects of
the root group and of its sub-groups.

The role that this class computes from the access level of GitLab is not the
role of the user in the desktop application: the application replaces it with
the role of the Keycloak groups (catalog_cache.apply_group_roles).

A server that does not answer (a network error, a timeout, an HTTP 5xx) raises
CatalogUnreachableError, so that the caller can use the last known list. A
refusal of the server (401, 403, 404) raises the plain CatalogError.
"""

from typing import Any, Dict, List, Tuple

from gitlab.exceptions import GitlabError

from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.project_catalog.catalog import (
    CatalogError,
    CatalogProject,
    CatalogRole,
    CatalogUnreachableError,
    DesktopIdentity,
)

# GitLab access levels: Reporter 20, Developer 30, Maintainer 40, Owner 50.
# The query with a minimum level returns the projects at that level or above.
# They are asked from the highest role to the lowest: a project takes the role
# of the first query that returns it. A Guest (10) is in none of them.
_ROLE_QUERIES: Tuple[Tuple[int, CatalogRole], ...] = (
    (40, CatalogRole.ADMINISTRATOR),
    (30, CatalogRole.AUTHOR),
    (20, CatalogRole.READER),
)


class GitLabCatalog:
    def __init__(self, client: Any, root_group_path: str) -> None:
        self.client: Any = client
        self.root_group_path: str = root_group_path.strip("/")

    def list_projects(self, identity: DesktopIdentity) -> List[CatalogProject]:
        del identity
        try:
            group = self.client.groups.get(self.root_group_path)
            roles: Dict[int, CatalogRole] = {}
            projects: Dict[int, Any] = {}
            for minimum_access_level_, role_ in _ROLE_QUERIES:
                # get_all: GitLab returns 20 projects per page by default.
                for project_ in group.projects.list(
                    include_subgroups=True,
                    archived=False,
                    min_access_level=minimum_access_level_,
                    get_all=True,
                ):
                    if project_.id not in roles:
                        roles[project_.id] = role_
                        projects[project_.id] = project_
        except OSError as exception_:
            # requests.ConnectionError and requests.Timeout are OSError.
            raise CatalogUnreachableError(
                self._create_unreachable_message(exception_)
            ) from exception_
        except GitlabError as exception_:
            if (
                exception_.response_code is None
                or exception_.response_code >= 500
            ):
                raise CatalogUnreachableError(
                    self._create_unreachable_message(exception_)
                ) from exception_
            raise CatalogError(
                self._create_refusal_message(exception_)
            ) from exception_
        return sorted(
            (
                self._project_to_catalog_project(project_, roles[id_])
                for id_, project_ in projects.items()
            ),
            key=lambda project_: project_.display_path,
        )

    # The messages reach the user, who does not know that GitLab is behind
    # the server: they do not name it.
    def _create_refusal_message(self, exception: Exception) -> str:
        return gettext(
            "The server refuses to list the projects of the group "
            "%(group)s: %(error)s"
        ) % {"group": self.root_group_path, "error": exception}

    def _create_unreachable_message(self, exception: Exception) -> str:
        return gettext(
            "The server cannot be reached to list the projects of the group "
            "%(group)s: %(error)s"
        ) % {"group": self.root_group_path, "error": exception}

    def _project_to_catalog_project(
        self, project: Any, role: CatalogRole
    ) -> CatalogProject:
        return CatalogProject(
            identifier=str(project.id),
            title=project.name,
            display_path=self._get_display_path(project.path_with_namespace),
            description=project.description or "",
            clone_url=project.http_url_to_repo,
            role=role,
        )

    def _get_display_path(self, path_with_namespace: str) -> str:
        """The path of a project under the root group, without that group."""
        prefix = self.root_group_path + "/"
        # GitLab finds a group without the case: the root of the settings can
        # be written in another case than the path that GitLab gives.
        if path_with_namespace.casefold().startswith(prefix.casefold()):
            return path_with_namespace[len(prefix) :]
        return path_with_namespace
