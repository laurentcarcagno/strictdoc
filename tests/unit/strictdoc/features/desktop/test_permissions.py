from typing import Optional

import pytest

from strictdoc.features.desktop.permissions import (
    can_commit,
    can_publish,
    can_resolve,
    can_send,
    can_update,
)
from strictdoc.features.roles.role_service import (
    ACTION_COMMIT,
    ACTION_PUBLISH,
    ACTION_RESOLVE,
    ACTION_SEND,
    ACTION_UPDATE,
    can_do_action,
)
from strictdoc.features.roles.roles import ROLES


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("administrator", True),
        ("publisher", True),
        ("author", True),
        # A reviewer and a reader send their own comments: the guard of the
        # commits (comment_guard.py) limits what they have to send.
        ("reviewer", True),
        ("reader", True),
        # A project that is not open in this session: the server decides.
        (None, True),
    ],
)
def test_001_who_sends(role: Optional[str], expected: bool) -> None:
    assert can_send(role) is expected


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("administrator", True),
        ("author", True),
        # A reviewer and a reader commit their comments: the guard limits
        # what goes in the commit.
        ("reviewer", True),
        ("reader", True),
        # The simulated catalog has no role: the commits are made.
        (None, True),
    ],
)
def test_002_who_commits_the_changes_of_a_request(
    role: Optional[str], expected: bool
) -> None:
    assert can_commit(role) is expected


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("administrator", True),
        ("publisher", True),
        ("author", False),
        ("reviewer", False),
        ("reader", False),
        # A project that is not open in this session: the server decides.
        (None, True),
    ],
)
def test_003_who_publishes(role: Optional[str], expected: bool) -> None:
    assert can_publish(role) is expected


@pytest.mark.parametrize("role", ROLES)
def test_004_the_rules_come_from_the_role_service(role: str) -> None:
    assert can_update(role) is can_do_action(role, ACTION_UPDATE)
    assert can_commit(role) is can_do_action(role, ACTION_COMMIT)
    assert can_send(role) is can_do_action(role, ACTION_SEND)
    assert can_resolve(role) is can_do_action(role, ACTION_RESOLVE)
    assert can_publish(role) is can_do_action(role, ACTION_PUBLISH)
