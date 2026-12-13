import time

import pytest

from strictdoc.features.projects import directory as directory_module
from strictdoc.features.projects.directory import (
    DirectoryError,
    KeycloakDirectory,
    directory_from_environment,
)
from tests.support.fake_keycloak import SECRET, FakeKeycloak

USERS = [
    {
        "username": "Bob",
        "firstName": "Bob",
        "lastName": "Martin",
        "email": "bob@example.org",
        "enabled": True,
    },
    {"username": "ann", "firstName": "Ann", "lastName": "", "enabled": True},
    {"username": "gone", "enabled": False},
    {"username": "", "enabled": True},
]


def _directory(url, secret=SECRET, ttl=300.0):
    return KeycloakDirectory(
        base_url=url,
        realm="infra",
        client_id="strictdoc-directory",
        client_secret=secret,
        ttl=ttl,
    )


GROUP = "/strictdoc/alpha/authors"


def test_001_it_lists_the_enabled_members_of_a_group_sorted_and_cached():
    with FakeKeycloak(USERS, {"strictdoc/alpha/authors": USERS}) as keycloak:
        directory = _directory(keycloak.url)
        members = directory.group_members(GROUP)
        assert members is not None
        assert [user_.username for user_ in members] == ["ann", "bob"]
        assert members[1].name == "Bob Martin"
        assert members[1].email == "bob@example.org"
        directory.group_members(GROUP)
        assert keycloak.group_requests == 1 and keycloak.tokens_issued == 1
        assert keycloak.member_requests == 1


def test_002_it_reads_every_page_of_members():
    many = [{"username": f"user{n:04d}", "enabled": True} for n in range(450)]
    with FakeKeycloak([], {"strictdoc/alpha/authors": many}) as keycloak:
        members = _directory(keycloak.url).group_members(GROUP)
        assert members is not None and len(members) == 450
        assert keycloak.member_requests == 3


def test_003_a_wrong_secret_or_a_down_server_is_an_error():
    with FakeKeycloak(USERS, {"strictdoc/alpha/authors": USERS}) as keycloak:
        with pytest.raises(DirectoryError):
            _directory(keycloak.url, secret="wrong").group_members(GROUP)
        keycloak.down = True
        with pytest.raises(DirectoryError):
            _directory(keycloak.url).group_members(GROUP)
    with pytest.raises(DirectoryError):
        _directory("http://127.0.0.1:9").group_members(GROUP)


def test_004_the_environment_configures_it(monkeypatch):
    monkeypatch.delenv("STRICTDOC_KEYCLOAK_URL", raising=False)
    assert directory_from_environment() is None
    monkeypatch.setenv("STRICTDOC_KEYCLOAK_URL", "http://kc:8080")
    assert directory_from_environment() is None  # no secret
    monkeypatch.setenv("STRICTDOC_KEYCLOAK_CLIENT_SECRET", "x")
    assert directory_from_environment() is not None


def test_005_a_missing_group_has_no_members():
    with FakeKeycloak(USERS, {"strictdoc/alpha/authors": USERS}) as keycloak:
        directory = _directory(keycloak.url)
        assert directory.group_members("/strictdoc/alpha/readers") is None
        assert directory.group_members("/strictdoc/alpha/authors") is not None


def test_006_after_a_failure_it_waits_before_asking_again(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    with FakeKeycloak(USERS, {"strictdoc/alpha/authors": USERS}) as keycloak:
        directory = _directory(keycloak.url)
        keycloak.down = True
        with pytest.raises(DirectoryError):
            directory.group_members(GROUP)
        keycloak.down = False
        # Keycloak is back, but the directory does not ask yet.
        clock[0] += directory_module.RETRY_AFTER - 1
        with pytest.raises(DirectoryError):
            directory.group_members(GROUP)
        assert keycloak.tokens_issued == 0 and keycloak.group_requests == 0
        clock[0] += 2
        assert directory.group_members(GROUP) is not None
        assert keycloak.group_requests == 1
