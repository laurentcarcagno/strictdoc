"""
The only place that decides the role of a user, on a project and on a
document, for the web server and for the desktop application.

The role on a project comes from the Keycloak groups of the user:

    /strictdoc/<project path>/{readers,reviewers,authors,publishers,admins}

The path of the project is its GitLab path under the root of the projects.
The group /strictdoc/_platform/admins makes a platform administrator. Groups
outside the root (for example /infra-admins) are ignored.

The role on a document starts from the role on the project. The REVIEWERS
metadata of the document lets a named user comment, and the OWNERS metadata
lets a named author publish the document.

The table PROJECT_ACTION_ROLES gives the lowest role for each action that the
sharing of a project allows (update, commit, send, resolve, publish) and for
the edit of a project beyond one's own comments (edit). Every role commits and
sends what the application let it commit: comment_guard.py limits a reader
and a reviewer to their own comments.

On the web, two cases exist. A server with several projects (the registry)
reads the groups of each project with get_registry_project_role and
get_platform_role. A server with one project keeps its option "roles", the
flat group names of each role, read by get_configured_role.

Nothing here reads a file, calls GitLab or talks to an identity provider.
"""

from typing import Dict, List, Mapping, Optional, Protocol, Sequence, Tuple

from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.features.hierarchy.levels import document_metadata
from strictdoc.features.reviewers.reviewers import (
    document_reviewers,
    parse_reviewers,
)
from strictdoc.features.roles.roles import (
    ROLE_ADMINISTRATOR,
    ROLE_AUTHOR,
    ROLE_PUBLISHER,
    ROLE_READER,
    ROLE_REVIEWER,
    resolve_role,
    role_allows,
    role_rank,
)

GROUP_ROOT = "/strictdoc"
PLATFORM_PATH = "_platform"
OWNERS_KEY = "OWNERS"
# The last part of the path of a group of a project, and the role it gives.
GROUP_ROLES: Dict[str, str] = {
    "readers": ROLE_READER,
    "reviewers": ROLE_REVIEWER,
    "authors": ROLE_AUTHOR,
    "publishers": ROLE_PUBLISHER,
    "admins": ROLE_ADMINISTRATOR,
}
ACTION_UPDATE = "update"
ACTION_COMMIT = "commit"
ACTION_SEND = "send"
ACTION_RESOLVE = "resolve"
ACTION_PUBLISH = "publish"
ACTION_EDIT = "edit"
# What the sharing of a project allows, and the lowest role for each.
PROJECT_ACTION_ROLES: Dict[str, str] = {
    ACTION_UPDATE: ROLE_READER,
    # Every role commits and sends what the application let it commit;
    # comment_guard.py limits a reader and a reviewer to their own comments.
    ACTION_COMMIT: ROLE_READER,
    ACTION_SEND: ROLE_READER,
    ACTION_RESOLVE: ROLE_AUTHOR,
    ACTION_PUBLISH: ROLE_PUBLISHER,
    # Change the project beyond one's own comments.
    ACTION_EDIT: ROLE_AUTHOR,
}


class RoleService(Protocol):
    def get_project_role(
        self, groups: Sequence[str], project_path: str
    ) -> Optional[str]: ...

    def get_project_paths(self, groups: Sequence[str]) -> List[str]: ...

    def is_platform_administrator(self, groups: Sequence[str]) -> bool: ...


class GroupRoleService:
    """The role service that reads the Keycloak groups of the user."""

    def __init__(self, root: str = GROUP_ROOT) -> None:
        self._prefix: str = root.rstrip("/") + "/"

    def get_project_role(
        self, groups: Sequence[str], project_path: str
    ) -> Optional[str]:
        """
        The highest role that the groups give on the project, or None. A
        platform administrator is administrator of every project.
        """
        wanted = _clean_path(project_path).casefold()
        if len(wanted) == 0:
            return None
        if self.is_platform_administrator(groups):
            return ROLE_ADMINISTRATOR
        best: Optional[str] = None
        for group_ in groups:
            parsed = self._parse_project_group(group_)
            if parsed is None or parsed[0].casefold() != wanted:
                continue
            if best is None or role_rank(parsed[1]) > role_rank(best):
                best = parsed[1]
        return best

    def get_project_paths(self, groups: Sequence[str]) -> List[str]:
        """The distinct paths of the projects that the groups name, sorted."""
        paths = set()
        for group_ in groups:
            parsed = self._parse_project_group(group_)
            if parsed is not None:
                paths.add(parsed[0])
        return sorted(paths)

    def is_platform_administrator(self, groups: Sequence[str]) -> bool:
        return get_platform_admins_group(self._prefix) in groups

    def _parse_project_group(self, group: str) -> Optional[Tuple[str, str]]:
        """(path of the project, role) of a group of a project, or None."""
        if not group.startswith(self._prefix):
            return None
        path, _, suffix = group[len(self._prefix) :].rpartition("/")
        if suffix not in GROUP_ROLES or len(path) == 0:
            return None
        if path.split("/")[0].casefold() == PLATFORM_PATH:
            return None
        return path, GROUP_ROLES[suffix]


def get_project_groups(
    project_path: str, root: str = GROUP_ROOT
) -> Dict[str, str]:
    """
    The group of each role of a project, from the lowest role to the highest:
    {"reader": "/strictdoc/<path>/readers", ...}.
    """
    prefix = root.rstrip("/") + "/" + _clean_path(project_path)
    return {
        role_: f"{prefix}/{suffix_}" for suffix_, role_ in GROUP_ROLES.items()
    }


def get_platform_admins_group(root: str = GROUP_ROOT) -> str:
    """The group of the platform administrators."""
    return f"{root.rstrip('/')}/{PLATFORM_PATH}/admins"


def get_registry_project_role(
    groups: Sequence[str], project_path: str, archived: bool = False
) -> Optional[str]:
    """
    The role that the groups give on a project of the registry of a server
    with several projects. An archived project is read-only for everybody who
    has a role in it, a platform administrator included.
    """
    role = GroupRoleService().get_project_role(groups, project_path)
    if role is not None and archived:
        return ROLE_READER
    return role


def get_platform_role(groups: Sequence[str]) -> Optional[str]:
    """Administrator for a platform administrator, otherwise None."""
    if GroupRoleService().is_platform_administrator(groups):
        return ROLE_ADMINISTRATOR
    return None


def get_configured_role(
    groups: Sequence[str], roles: Mapping[str, Sequence[str]]
) -> Optional[str]:
    """
    The role of a server with one project: the highest role of its option
    "roles" (flat group names) that one of the groups gives, or None.
    """
    return resolve_role(groups, roles)


def document_owners(document: SDocDocument) -> List[str]:
    """The user names in the OWNERS metadata of the document."""
    return parse_reviewers(document_metadata(document).get(OWNERS_KEY, ""))


def get_document_role(
    project_role: Optional[str], user: str, document: SDocDocument
) -> Optional[str]:
    """
    The role of the user on the document. It never goes below the role on the
    project. A user named in REVIEWERS is at least reviewer. An author named in
    OWNERS is publisher. A user without a role on the project has none.
    """
    if project_role is None:
        return None
    name = user.strip().lower()
    role = project_role
    if name in document_reviewers(document) and not role_allows(
        role, ROLE_REVIEWER
    ):
        role = ROLE_REVIEWER
    if role == ROLE_AUTHOR and name in document_owners(document):
        role = ROLE_PUBLISHER
    return role


def can_publish_document(
    project_role: Optional[str], user: str, document: SDocDocument
) -> bool:
    """
    A document that the application never writes (autogen) is not published:
    it has no file of the project to tag.
    """
    if document.autogen:
        return False
    return role_allows(
        get_document_role(project_role, user, document), ROLE_PUBLISHER
    )


def get_action_role(action: str) -> str:
    """
    The lowest role for an action of PROJECT_ACTION_ROLES. Raise KeyError for
    an action that is not in the table.
    """
    return PROJECT_ACTION_ROLES[action]


def can_do_action(role: str, action: str) -> bool:
    """True when the role is enough for the action."""
    return role_allows(role, get_action_role(action))


def _clean_path(path: str) -> str:
    return path.strip().strip("/")
