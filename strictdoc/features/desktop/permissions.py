"""
What a role may do with the sharing of a project, in the desktop application.

The rules are in strictdoc/features/roles/role_service.py. This module adds
only the case of an unknown role (None, for a project of the simulated catalog
or a project that is not open yet): the server of the project then decides, and
its refusal is shown.
"""

from typing import Dict, Optional, Tuple

from strictdoc.features.roles.role_service import (
    ACTION_COMMIT,
    ACTION_PUBLISH,
    ACTION_RESOLVE,
    ACTION_SEND,
    ACTION_UPDATE,
    can_do_action,
    get_action_role,
)

RouteKey = Tuple[str, str]


def can_send(role: Optional[str]) -> bool:
    """
    True when a user with this role sends the changes of a project to the
    server: an author and above do, a reader does not (a reader receives the
    updates and sends nothing).

    A role that is not known, for a project that is not open, does not stop
    the sending: the server of the project decides, and its refusal is shown.
    """
    return role is None or can_do_action(role, ACTION_SEND)


def can_commit(role: Optional[str]) -> bool:
    """
    True when the changes of a request that this role made go in a commit: the
    role of an author and above. A user who cannot send the commit and cannot
    move forward from it (a reader, a reviewer) makes none. A project of the
    simulated catalog has no role: its commits are made.
    """
    return role is None or can_do_action(role, ACTION_COMMIT)


def can_update(role: Optional[str]) -> bool:
    """
    True when the user receives the changes of the others. Every role does: a
    reader follows the work of the others. What a reader does with a change
    that his own comments overlap is in project_sync.py.
    """
    return role is None or can_do_action(role, ACTION_UPDATE)


def can_resolve(role: Optional[str]) -> bool:
    """
    True when the user chooses between the versions of a document that two
    people changed, and when he puts the choice off for good (abandons it).
    """
    return role is None or can_do_action(role, ACTION_RESOLVE)


def can_abandon(role: Optional[str]) -> bool:
    """True when the user abandons a merge that waits: as can_resolve."""
    return can_resolve(role)


def can_publish(role: Optional[str]) -> bool:
    """
    True when the user publishes a version of a document (the tag that every
    user then sees): a publisher and an administrator.
    """
    return role is None or can_do_action(role, ACTION_PUBLISH)


def get_resolve_role() -> str:
    """The lowest role that can_resolve and can_abandon accept."""
    return get_action_role(ACTION_RESOLVE)


def get_route_role_overrides() -> Dict[RouteKey, str]:
    """
    The roles that the routes of the synchronization need in the desktop
    application, where the table of the roles of the web server says
    "administrator". The server of the application gives them to its role
    middleware; the web server never reads them, so its rules do not change.
    """
    resolve_role = get_resolve_role()
    return {
        ("POST", "/actions/git/sync"): get_action_role(ACTION_UPDATE),
        ("POST", "/actions/git/sync/resolve"): resolve_role,
        ("POST", "/actions/git/sync/abort"): resolve_role,
        ("GET", "/actions/git/sync_conflicts"): resolve_role,
    }
