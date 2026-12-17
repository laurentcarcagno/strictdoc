import pytest

from strictdoc.helpers.exception import StrictDocException
from tests.support.kb_fixture import make_kb_config


def test_001_the_default_configuration_is_valid():
    make_kb_config().validate()


@pytest.mark.parametrize(
    "url",
    ["http://kb.internal", "https://kb.karka.lan", "http://127.0.0.1:8080"],
)
def test_002_the_address_is_https_or_the_internal_one(url):
    make_kb_config(url=url).validate()


@pytest.mark.parametrize(
    "url", ["http://evil.example", "ftp://kb.internal", "kb.internal", ""]
)
def test_003_any_other_address_is_refused(url):
    with pytest.raises(StrictDocException):
        make_kb_config(url=url).validate()


def test_004_the_token_endpoint_is_https_or_the_internal_relay():
    make_kb_config(
        token_url="http://keycloak-admin:8080/realms/infra/protocol/openid-connect/token"
    ).validate()
    with pytest.raises(StrictDocException):
        make_kb_config(token_url="http://kb.internal/token").validate()
    with pytest.raises(StrictDocException):
        make_kb_config(token_url="http://other.example/token").validate()


def test_005_only_tools_that_read_are_allowed():
    with pytest.raises(StrictDocException, match="drop_table"):
        make_kb_config(tools=["search", "drop_table"]).validate()
    with pytest.raises(StrictDocException):
        make_kb_config(tools=[]).validate()


@pytest.mark.parametrize("steps", [0, 13])
def test_006_the_rounds_are_bounded(steps):
    with pytest.raises(StrictDocException):
        make_kb_config(max_steps=steps).validate()


def test_007_a_mission_is_needed():
    with pytest.raises(StrictDocException):
        make_kb_config(mission=" ").validate()


def _user_token() -> str:
    return "user-token-1"


def test_008_a_user_token_needs_no_token_url_nor_secret() -> None:
    make_kb_config(
        url="https://kb.example",
        token_url="",
        client_id="",
        secret_env="",
        access_token=_user_token,
    ).validate()
    # The mission and the tools are checked in this mode too.
    with pytest.raises(StrictDocException):
        make_kb_config(
            url="https://kb.example",
            token_url="",
            mission=" ",
            access_token=_user_token,
        ).validate()
    with pytest.raises(StrictDocException):
        make_kb_config(
            url="https://kb.example",
            token_url="",
            tools=["drop_table"],
            access_token=_user_token,
        ).validate()
    # The service account needs its secret.
    with pytest.raises(StrictDocException):
        make_kb_config(secret_env="").validate()


@pytest.mark.parametrize(
    ("url", "is_valid"),
    [
        ("https://kb.example", True),
        ("http://127.0.0.1:8123", True),
        ("http://localhost:8123", True),
        ("http://kb.example", False),
        ("http://kb.internal", False),
        ("ftp://kb.example", False),
        ("kb.example", False),
        ("", False),
    ],
)
def test_009_a_user_token_goes_only_to_https_or_the_loopback(
    url: str, is_valid: bool
) -> None:
    config = make_kb_config(url=url, token_url="", access_token=_user_token)
    if is_valid:
        config.validate()
    else:
        with pytest.raises(StrictDocException):
            config.validate()


def test_010_the_function_of_the_token_is_not_in_the_representation() -> None:
    config = make_kb_config(access_token=_user_token)
    assert "access_token" not in repr(config)
    assert "_user_token" not in repr(config)
    assert "user-token-1" not in repr(config)
    # Two configurations that differ by this function only are equal.
    assert config == make_kb_config()
