"""
What a role may do with the sharing of a project, in the desktop application.

The rules are in strictdoc/features/roles/role_service.py. This module adds
only the case of an unknown role (None, for a project of the simulated catalog
or a project that is not open yet): the server of the project then decides, and
its refusal is shown.
"""

from typing import Dict, Optional, Tuple

from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.features.roles import role_service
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
    server. Every role sends what the application let it commit. A reader and
    a reviewer have only their own comments to send, which comment_guard.py
    holds to the comments. A reader that no document names as a reviewer has
    nothing to send.

    A role that is not known, for a project that is not open, does not stop
    the sending: the server of the project decides, and its refusal is shown.
    """
    return role is None or can_do_action(role, ACTION_SEND)


def can_commit(role: Optional[str]) -> bool:
    """
    True when the changes of a request that this role made go in a commit:
    every role. The gate commits the end of a request only for the routes at
    the level of ACTION_EDIT, and comment_guard.py limits a reader and a
    reviewer to their own comments. A project of the simulated catalog has no
    role: its commits are made.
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


def can_publish_document(
    role: Optional[str], user: str, document: SDocDocument
) -> bool:
    """
    True when the user publishes an edition of this document: a publisher and
    an administrator of the project publish every document, and an author
    publishes the documents that name him in OWNERS. A reader and a reviewer
    never do. A role that is not known is treated as in can_publish: the server
    of the project decides.
    """
    return role is None or role_service.can_publish_document(
        role, user, document
    )


def get_resolve_role() -> str:
    """The lowest role that can_resolve and can_abandon accept."""
    return get_action_role(ACTION_RESOLVE)


def get_route_role_overrides() -> Dict[RouteKey, str]:
    """
    The roles that the routes of the synchronization need in the desktop
    application, where the table of the roles of the web server says
    "administrator". The server of the application gives them to its role
    middleware; the web server never reads them, so its rules do not change.
    The routes of the publication are not here: the table of the web server
    already opens them to an author, and the route then checks the document
    (can_publish_document).
    """
    resolve_role = get_resolve_role()
    return {
        ("POST", "/actions/git/sync"): get_action_role(ACTION_UPDATE),
        ("POST", "/actions/git/sync/resolve"): resolve_role,
        ("POST", "/actions/git/sync/abort"): resolve_role,
        ("GET", "/actions/git/sync_conflicts"): resolve_role,
    }
