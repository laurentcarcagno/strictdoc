"""
The sign-in to Keycloak, chained to the one of GitLab: the groups of the
token give the roles and the projects of the catalog.
"""

import base64
import json
import re
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import pytest
from starlette.testclient import TestClient

from strictdoc.features.desktop import oidc_keycloak
from strictdoc.features.desktop.catalog_cache import (
    CachedCatalog,
    CatalogCache,
    read_catalog,
)
from strictdoc.features.desktop.oauth_gitlab import (
    GitLabSession,
    GitLabTokens,
    GitLabUser,
    OAuthError,
    PendingSignIn,
)
from strictdoc.features.desktop.oidc_keycloak import (
    KEYCLOAK_CALLBACK_PATH,
    KEYCLOAK_SECRET_NAME_PREFIX,
    KeycloakSignIn,
    create_keycloak_keeper,
    create_keycloak_user,
    get_token_groups,
    is_same_user,
    read_token_claims,
)
from strictdoc.features.desktop.secret_store import MemorySecretStore
from strictdoc.features.desktop.settings import (
    DEFAULT_KEYCLOAK_CLIENT_ID,
    TEST_GITLAB_URL,
    TEST_KEYCLOAK_URL,
    DesktopSettings,
    get_default_keycloak_url,
    load_settings,
    save_settings,
)
from strictdoc.features.desktop.token_store import (
    SignInStatus,
    TokenKeeper,
    get_token_secret_name,
)
from strictdoc.features.i18n import i18n
from strictdoc.features.project_catalog.catalog import (
    CatalogProject,
    CatalogRole,
    DesktopIdentity,
)
from tests.end2end.desktop.fake_gitlab import (
    CATALOG_UNAVAILABLE,
    CLIENT_ID,
    DEVELOPER,
    DISPLAY_NAME,
    EMAIL,
    KEYCLOAK_CLIENT_ID,
    OTHER_GROUPS,
    REFRESH_INVALID_GRANT,
    USERNAME,
    FakeGitLab,
    create_jwt,
    follow_keycloak_authorization,
    sign_in_on_keycloak_page,
)
from tests.unit.strictdoc.features.desktop.test_project_roles import (
    IDENTIFIER,
    PORT,
    Environment,
)

ISIS_GROUP = "/strictdoc/satellites/isis"
AUTHORIZATION_PATH = "/protocol/openid-connect/auth"
ANOTHER_APPLICATION = "The sign-in server gave a token for another application."


class Clock:
    def __init__(self) -> None:
        self.now: float = time.time()

    def __call__(self) -> float:
        return self.now


class RecordingSecretStore(MemorySecretStore):
    def get_names(self) -> List[str]:
        return sorted(self._secrets)


@pytest.fixture(name="restore_language", autouse=True)
def fixture_restore_language() -> Iterator[None]:
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


@pytest.fixture(name="fake_gitlab")
def fixture_fake_gitlab() -> Iterator[FakeGitLab]:
    with FakeGitLab() as fake_gitlab:
        yield fake_gitlab


@pytest.fixture(name="clock")
def fixture_clock() -> Clock:
    return Clock()


@pytest.fixture(name="environment")
def fixture_environment(
    tmp_path: Path, fake_gitlab: FakeGitLab, clock: Clock
) -> Iterator[Environment]:
    environment = Environment(tmp_path, fake_gitlab, clock=clock)
    yield environment
    environment.keeper.close()
    environment.keycloak_keeper.close()


def _create_settings(fake_gitlab: FakeGitLab) -> DesktopSettings:
    return DesktopSettings(
        catalog_provider="gitlab",
        gitlab_url=fake_gitlab.url,
        oauth_client_id=CLIENT_ID,
        keycloak_url=fake_gitlab.keycloak_url,
        keycloak_client_id=KEYCLOAK_CLIENT_ID,
        gitlab_projects_root="demo",
    )


def _create_gitlab_user() -> GitLabUser:
    return GitLabUser(USERNAME, DISPLAY_NAME, EMAIL)


def _sign_in(
    fake_gitlab: FakeGitLab,
    *,
    sign_in: Optional[KeycloakSignIn] = None,
    gitlab_user: Optional[GitLabUser] = None,
    clock: Optional[Clock] = None,
) -> GitLabSession:
    """Run the whole silent sign-in against the fake Keycloak."""
    if fake_gitlab.keycloak_has_session is None:
        fake_gitlab.keycloak_has_session = True
    if sign_in is None:
        sign_in = (
            KeycloakSignIn(clock=clock)
            if clock is not None
            else KeycloakSignIn()
        )
    url = sign_in.start(
        settings=_create_settings(fake_gitlab), port=PORT, is_silent=True
    )
    query = follow_keycloak_authorization(url)
    return sign_in.complete(
        state=query["state"],
        code=query["code"],
        gitlab_user=(
            gitlab_user if gitlab_user is not None else _create_gitlab_user()
        ),
    )


def _create_client(environment: Environment) -> TestClient:
    return TestClient(
        environment.application,
        base_url=f"http://127.0.0.1:{PORT}",
        follow_redirects=False,
    )


def _get_query(url: str) -> Dict[str, str]:
    return {
        name_: values_[0]
        for name_, values_ in parse_qs(urlparse(url).query).items()
    }


def _authorize_at_gitlab(url: str) -> str:
    """The callback path that the page of the fake GitLab sends to."""
    with urllib.request.urlopen(url, timeout=10) as answer_:
        page = answer_.read().decode("utf-8")
    found = re.search(r'window\.location = "([^"]+)";', page)
    assert found is not None
    parts = urlparse(found.group(1))
    return f"{parts.path}?{parts.query}"


def _encode(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _create_token(payload: bytes) -> str:
    return f"{_encode(b'{}')}.{_encode(payload)}.{_encode(b'signature')}"


def test_001_the_silent_authorization_asks_keycloak_with_pkce(
    fake_gitlab: FakeGitLab,
) -> None:
    url = KeycloakSignIn().start(
        settings=_create_settings(fake_gitlab), port=PORT, is_silent=True
    )

    parts = urlparse(url)
    query = _get_query(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == (
        fake_gitlab.keycloak_url + AUTHORIZATION_PATH
    )
    assert query["client_id"] == KEYCLOAK_CLIENT_ID
    assert query["redirect_uri"] == (
        f"http://127.0.0.1:{PORT}/__desktop/oidc/callback"
    )
    assert query["response_type"] == "code"
    assert query["scope"] == oidc_keycloak.OIDC_SCOPES
    assert query["code_challenge_method"] == "S256"
    assert len(query["code_challenge"]) >= 43
    assert len(query["state"]) >= 32
    assert query["prompt"] == "none"


def test_002_the_sign_in_page_is_asked_without_prompt(
    fake_gitlab: FakeGitLab,
) -> None:
    url = KeycloakSignIn().start(
        settings=_create_settings(fake_gitlab), port=PORT, is_silent=False
    )

    assert "prompt" not in _get_query(url)


def test_003_the_code_gives_a_session_and_the_groups_of_the_token(
    fake_gitlab: FakeGitLab,
) -> None:
    fake_gitlab.keycloak_groups = [f"{ISIS_GROUP}/authors", *OTHER_GROUPS]

    session = _sign_in(fake_gitlab)

    assert session.user.username == USERNAME
    assert get_token_groups(session.tokens.access_token) == (
        f"{ISIS_GROUP}/authors",
        *OTHER_GROUPS,
    )
    (request,) = fake_gitlab.keycloak_authorization_requests
    assert request["prompt"] == "none"
    assert fake_gitlab.keycloak_login_page_count == 0


def test_004_a_state_works_once(fake_gitlab: FakeGitLab) -> None:
    fake_gitlab.keycloak_has_session = True
    sign_in = KeycloakSignIn()
    url = sign_in.start(
        settings=_create_settings(fake_gitlab), port=PORT, is_silent=True
    )
    query = follow_keycloak_authorization(url)
    sign_in.complete(
        state=query["state"],
        code=query["code"],
        gitlab_user=_create_gitlab_user(),
    )

    with pytest.raises(OAuthError, match="not valid or has expired"):
        sign_in.complete(
            state=query["state"],
            code=query["code"],
            gitlab_user=_create_gitlab_user(),
        )
    assert not sign_in.is_valid_state(query["state"])


@pytest.mark.parametrize("claim", ["iss", "azp"])
def test_005_a_token_of_another_realm_or_application_is_refused(
    fake_gitlab: FakeGitLab, monkeypatch: pytest.MonkeyPatch, claim: str
) -> None:
    claims = {
        "iss": fake_gitlab.keycloak_url,
        "azp": KEYCLOAK_CLIENT_ID,
        "preferred_username": USERNAME,
    }
    claims[claim] = "another"
    forged = create_jwt(claims)

    def exchange(*arguments: Any, **keywords: Any) -> GitLabTokens:
        del arguments, keywords
        return GitLabTokens(forged, "refresh", time.time() + 300)

    monkeypatch.setattr(oidc_keycloak, "exchange_keycloak_code", exchange)
    adopted: List[GitLabSession] = []

    def listen(pending: PendingSignIn, session: GitLabSession) -> None:
        del pending
        adopted.append(session)

    sign_in = KeycloakSignIn(session_listener=listen)

    with pytest.raises(OAuthError) as error:
        _sign_in(fake_gitlab, sign_in=sign_in)

    assert str(error.value) == ANOTHER_APPLICATION
    assert adopted == []
    assert forged not in str(error.value)
    # The tokens of the refused sign-in are revoked, refresh token first.
    assert fake_gitlab.keycloak_revoked_tokens == ["refresh", forged]


def test_006_the_keycloak_account_must_be_the_gitlab_account(
    fake_gitlab: FakeGitLab,
) -> None:
    fake_gitlab.keycloak_username = "someone"

    # Another name and another address.
    with pytest.raises(OAuthError) as error:
        _sign_in(
            fake_gitlab,
            gitlab_user=GitLabUser(USERNAME, DISPLAY_NAME, "other@example.org"),
        )
    assert str(error.value) == (
        "The account of this sign-in (someone) is not the one of your "
        f"projects ({USERNAME}). Sign out, then sign in again."
    )
    i18n.set_language("fr")
    with pytest.raises(OAuthError) as french_error:
        _sign_in(
            fake_gitlab,
            gitlab_user=GitLabUser(USERNAME, DISPLAY_NAME, "other@example.org"),
        )
    assert str(french_error.value) == (
        "Le compte de cette connexion (someone) n'est pas celui de vos "
        f"projets ({USERNAME}). Déconnectez-vous, puis reconnectez-vous."
    )
    i18n.set_language(i18n.DEFAULT_LANGUAGE)

    # The sign-in that is refused leaves no session open in Keycloak.
    assert len(fake_gitlab.keycloak_revoked_tokens) == 4
    revoked_claims = read_token_claims(fake_gitlab.keycloak_revoked_tokens[1])
    assert revoked_claims["preferred_username"] == "someone"
    fake_gitlab.keycloak_revoked_tokens.clear()

    # The same name, with another case.
    fake_gitlab.keycloak_username = "SomeOne"
    session = _sign_in(
        fake_gitlab,
        gitlab_user=GitLabUser("someone", "Some One", "other@example.org"),
    )
    assert session.user.username == "SomeOne"

    # Another name and the same address.
    fake_gitlab.keycloak_username = "another-name"
    session = _sign_in(
        fake_gitlab,
        gitlab_user=GitLabUser("someone", "Some One", EMAIL.upper()),
    )
    assert session.user.username == "another-name"

    # Another name and the same address, that Keycloak did not verify.
    fake_gitlab.keycloak_email_verified = False
    with pytest.raises(OAuthError, match="is not the one of your projects"):
        _sign_in(
            fake_gitlab,
            gitlab_user=GitLabUser("someone", "Some One", EMAIL.upper()),
        )
    fake_gitlab.keycloak_email_verified = True

    # Nobody is signed in to GitLab.
    sign_in = KeycloakSignIn()
    url = sign_in.start(
        settings=_create_settings(fake_gitlab), port=PORT, is_silent=True
    )
    query = follow_keycloak_authorization(url)
    with pytest.raises(OAuthError, match="The sign-in has ended"):
        sign_in.complete(
            state=query["state"], code=query["code"], gitlab_user=None
        )


@pytest.mark.parametrize(
    ("token", "claims", "groups"),
    [
        ("", {}, ()),
        ("a.b", {}, ()),
        ("a.b.c.d", {}, ()),
        ("a.!!.c", {}, ()),
        ("a.a.c", {}, ()),
        (_create_token(b"not json"), {}, ()),
        (_create_token(b"\xff\xfe"), {}, ()),
        (_create_token(b"[1, 2]"), {}, ()),
        (_create_token(b"[" * 100000), {}, ()),
        (_create_token(b'{"sub": "a"}'), {"sub": "a"}, ()),
        (_create_token(b'{"groups": "/strictdoc/a/readers"}'), None, ()),
        (_create_token(b'{"groups": {"a": 1}}'), None, ()),
        (
            _create_token(b'{"groups": ["/a", 3, null, "/b"]}'),
            None,
            ("/a", "/b"),
        ),
    ],
)
def test_007_the_claims_of_a_damaged_token_are_empty(
    token: str, claims: Optional[Dict[str, Any]], groups: Tuple[str, ...]
) -> None:
    if claims is not None:
        assert read_token_claims(token) == claims
    assert get_token_groups(token) == groups


def test_008_the_tokens_are_kept_under_keycloak_and_the_host(
    fake_gitlab: FakeGitLab,
) -> None:
    store = RecordingSecretStore()
    keeper = create_keycloak_keeper(store, use_timer=False)
    sign_in = KeycloakSignIn(session_listener=keeper.adopt_sign_in)
    fake_gitlab.keycloak_groups = [f"{ISIS_GROUP}/readers"]

    _sign_in(fake_gitlab, sign_in=sign_in)

    host = urlparse(fake_gitlab.keycloak_url).netloc
    assert store.get_names() == [f"{KEYCLOAK_SECRET_NAME_PREFIX}{host}"]
    assert store.get_names() == [
        get_token_secret_name(
            fake_gitlab.keycloak_url, KEYCLOAK_SECRET_NAME_PREFIX
        )
    ]
    # The next launch finds the session, with no network.
    fake_gitlab.stop()
    next_keeper = create_keycloak_keeper(store, use_timer=False)
    next_keeper.restore(
        gitlab_url=fake_gitlab.keycloak_url, client_id=KEYCLOAK_CLIENT_ID
    )
    session = next_keeper.session
    assert session is not None
    assert session.user.username == USERNAME
    token = next_keeper.get_access_token()
    assert token is not None
    assert get_token_groups(token) == (f"{ISIS_GROUP}/readers",)


def test_009_the_renewal_brings_the_new_groups(
    fake_gitlab: FakeGitLab, clock: Clock
) -> None:
    keeper = create_keycloak_keeper(
        MemorySecretStore(), clock=clock, use_timer=False
    )
    sign_in = KeycloakSignIn(clock=clock, session_listener=keeper.adopt_sign_in)
    fake_gitlab.keycloak_groups = [f"{ISIS_GROUP}/readers"]
    _sign_in(fake_gitlab, sign_in=sign_in)
    first_token = keeper.get_access_token()
    assert first_token is not None
    assert get_token_groups(first_token) == (f"{ISIS_GROUP}/readers",)

    fake_gitlab.keycloak_groups = [f"{ISIS_GROUP}/admins"]
    clock.now += 250
    token = keeper.get_access_token()

    assert token is not None and token != first_token
    assert get_token_groups(token) == (f"{ISIS_GROUP}/admins",)
    session = keeper.session
    assert session is not None and session.user.username == USERNAME


def test_010_a_refused_renewal_ends_the_keycloak_session(
    fake_gitlab: FakeGitLab, clock: Clock
) -> None:
    store = RecordingSecretStore()
    keeper = create_keycloak_keeper(store, clock=clock, use_timer=False)
    sign_in = KeycloakSignIn(clock=clock, session_listener=keeper.adopt_sign_in)
    _sign_in(fake_gitlab, sign_in=sign_in)
    assert len(store.get_names()) == 1

    fake_gitlab.keycloak_refresh_mode = REFRESH_INVALID_GRANT
    clock.now += 301

    assert keeper.get_access_token() is None
    assert keeper.status is SignInStatus.SIGNED_OUT
    assert keeper.is_refused
    assert store.get_names() == []


def test_011_the_sign_in_chains_gitlab_and_keycloak_with_no_screen(
    environment: Environment,
) -> None:
    fake_gitlab = environment.fake_gitlab
    client = _create_client(environment)

    response = client.post("/sign-in")
    assert response.status_code == 303
    assert "/oauth/authorize" in response.headers["location"]
    response = client.get(_authorize_at_gitlab(response.headers["location"]))

    # GitLab called back: the next page is the one of Keycloak, silent.
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith(fake_gitlab.keycloak_url + AUTHORIZATION_PATH)
    assert _get_query(location)["prompt"] == "none"
    query = follow_keycloak_authorization(location)
    response = client.get(KEYCLOAK_CALLBACK_PATH, params=query)

    assert response.status_code == 200
    assert 'data-testid="signed-in"' in response.text
    (request,) = fake_gitlab.keycloak_authorization_requests
    assert request["prompt"] == "none"
    assert fake_gitlab.keycloak_login_page_count == 0
    page = client.get("/").text
    assert "ISIS" in page
    assert 'data-role="reader"' in page


def test_012_without_a_session_the_keycloak_page_comes_once(
    environment: Environment,
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.keycloak_has_session = False
    environment.sign_in_to_gitlab()
    client = _create_client(environment)

    # The silent request is refused: the page of Keycloak comes.
    response = client.post("/sign-in")
    assert response.status_code == 303
    silent_query = _get_query(response.headers["location"])
    assert silent_query["prompt"] == "none"
    response = client.get(
        KEYCLOAK_CALLBACK_PATH,
        params={"error": "login_required", "state": silent_query["state"]},
    )
    assert response.status_code == 303
    page_url = response.headers["location"]
    assert page_url.startswith(fake_gitlab.keycloak_url + AUTHORIZATION_PATH)
    assert "prompt" not in _get_query(page_url)

    # The same error for a state that was not silent is a message.
    response = client.get(
        KEYCLOAK_CALLBACK_PATH,
        params={
            "error": "login_required",
            "state": _get_query(page_url)["state"],
        },
    )
    assert response.status_code == 200
    assert "location" not in response.headers
    assert "The server refused the sign-in (login_required)." in response.text
    assert fake_gitlab.keycloak_login_page_count == 0

    # Again, and this time the user signs in on the page.
    response = client.post("/sign-in")
    response = client.get(
        KEYCLOAK_CALLBACK_PATH,
        params={
            "error": "login_required",
            "state": _get_query(response.headers["location"])["state"],
        },
    )
    query = sign_in_on_keycloak_page(response.headers["location"])
    response = client.get(KEYCLOAK_CALLBACK_PATH, params=query)

    assert response.status_code == 200
    assert 'data-testid="signed-in"' in response.text
    assert fake_gitlab.keycloak_login_page_count == 1
    assert environment.keycloak_keeper.session is not None


def test_013_signed_in_to_gitlab_the_button_asks_keycloak_only(
    environment: Environment,
) -> None:
    environment.sign_in()
    environment.keycloak_keeper.sign_out()
    client = _create_client(environment)

    page = client.get("/").text
    assert 'data-testid="catalog-sign-in-required"' in page
    assert 'data-testid="sign-in"' in page
    response = client.post("/sign-in")
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith(
        environment.fake_gitlab.keycloak_url + AUTHORIZATION_PATH
    )
    assert "/oauth/authorize" not in location
    response = client.post("/projects/open", data={"identifier": IDENTIFIER})
    assert "Sign in to see your projects." in response.text


def test_014_a_project_needs_a_group_and_the_access_of_gitlab(
    environment: Environment,
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.projects.clear()
    fake_gitlab.access_levels.clear()
    for id_, name_ in ((10, "Alpha"), (11, "Bravo"), (12, "Charlie")):
        fake_gitlab.add_project(id_, name_, environment.clone_url, DEVELOPER)
    # Charlie: a group, but no access in GitLab.
    del fake_gitlab.access_levels[12]
    fake_gitlab.keycloak_groups = [
        "/strictdoc/alpha/readers",
        "/strictdoc/charlie/admins",
        "/infra-admins",
    ]

    environment.sign_in()
    page = _create_client(environment).get("/").text

    assert "Alpha" in page
    assert 'data-role="reader"' in page
    assert "Bravo" not in page
    assert "Charlie" not in page


@pytest.mark.parametrize(
    ("suffix", "role", "label"),
    [
        ("readers", "reader", "lecteur"),
        ("reviewers", "reviewer", "relecteur"),
        ("authors", "author", "auteur"),
        ("publishers", "publisher", "publieur"),
        ("admins", "administrator", "administrateur"),
    ],
)
def test_015_each_group_gives_its_role(
    environment: Environment, suffix: str, role: str, label: str
) -> None:
    environment.fake_gitlab.keycloak_groups = [f"{ISIS_GROUP}/{suffix}"]
    environment.sign_in()
    client = _create_client(environment)

    assert f'data-role="{role}"' in client.get("/").text
    i18n.set_language("fr")
    assert label in client.get("/").text


def test_016_the_path_of_the_project_is_compared_without_case(
    environment: Environment,
) -> None:
    environment.fake_gitlab.keycloak_groups = [
        "/strictdoc/SATELLITES/Isis/authors"
    ]
    environment.sign_in()

    assert 'data-role="author"' in _create_client(environment).get("/").text


def test_017_a_platform_administrator_administers_every_listed_project(
    environment: Environment,
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.add_project(
        3, "Orion", environment.clone_url, DEVELOPER, subgroup="satellites"
    )
    fake_gitlab.keycloak_groups = ["/strictdoc/_platform/admins"]
    environment.sign_in()

    page = _create_client(environment).get("/").text

    assert "ISIS" in page and "Orion" in page
    # The project that GitLab does not list stays out.
    assert "Hidden" not in page
    assert page.count('data-role="administrator"') == 2


def test_018_keycloak_out_of_reach_gives_the_last_known_list(
    environment: Environment, clock: Clock, tmp_path: Path
) -> None:
    environment.sign_in()
    client = _create_client(environment)
    assert 'data-role="reader"' in client.get("/").text
    folder = tmp_path / "workspace"
    folder.mkdir()
    environment.open_project(client, folder)
    environment.manager.stop_servers()
    environment.principals.clear()
    environment.servers.clear()

    environment.fake_gitlab.keycloak_mode = CATALOG_UNAVAILABLE
    clock.now += 301
    client.post("/catalog/refresh")
    page = client.get("/").text

    assert 'data-testid="catalog-last-known"' in page
    assert "ISIS" in page
    assert 'data-role="reader"' in page
    response = client.post("/projects/open", data={"identifier": IDENTIFIER})
    assert response.status_code == 303
    assert environment.principals.get_role(IDENTIFIER) == "reader"


def test_019_another_user_in_keycloak_lists_nothing(
    environment: Environment,
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.user_email = "jeanne@example.org"
    environment.sign_in_to_gitlab()
    environment.keycloak_keeper.adopt(
        gitlab_url=fake_gitlab.keycloak_url,
        client_id=KEYCLOAK_CLIENT_ID,
        session=GitLabSession(
            tokens=GitLabTokens(
                create_jwt({"groups": [f"{ISIS_GROUP}/admins"]}),
                "refresh",
                time.time() + 300,
            ),
            user=GitLabUser("someone", "Some One", "someone@example.org"),
        ),
    )

    page = _create_client(environment).get("/").text

    assert 'data-testid="catalog-sign-in-required"' in page
    assert "ISIS" not in page


def test_020_incomplete_keycloak_settings_are_said(
    environment: Environment,
) -> None:
    settings = load_settings(environment.settings_path)
    settings.keycloak_url = ""
    save_settings(settings, environment.settings_path)
    environment.sign_in_to_gitlab()

    page = _create_client(environment).get("/").text

    assert 'data-testid="catalog-settings-incomplete"' in page
    assert 'data-testid="sign-in"' not in page


def test_021_the_settings_of_keycloak(
    environment: Environment, tmp_path: Path
) -> None:
    assert DesktopSettings().keycloak_url == ""
    assert DesktopSettings().keycloak_client_id == DEFAULT_KEYCLOAK_CLIENT_ID
    assert DEFAULT_KEYCLOAK_CLIENT_ID == "strictdoc-desktop"
    assert get_default_keycloak_url(TEST_GITLAB_URL) == TEST_KEYCLOAK_URL
    assert get_default_keycloak_url(TEST_GITLAB_URL + "/") == TEST_KEYCLOAK_URL
    assert get_default_keycloak_url("https://gitlab.example.org") == ""
    path = tmp_path / "defaults.json"
    for gitlab_url_, expected_ in (
        (TEST_GITLAB_URL, TEST_KEYCLOAK_URL),
        ("https://gitlab.example.org", ""),
    ):
        path.write_text(json.dumps({"gitlab_url": gitlab_url_}))
        loaded = load_settings(path)
        assert loaded.keycloak_url == expected_
        assert loaded.keycloak_client_id == "strictdoc-desktop"
    # The round trip, and no token in any file.
    saved = DesktopSettings(
        keycloak_url="https://sso.example.org/realms/Infra",
        keycloak_client_id="another-client",
    )
    save_settings(saved, path)
    reloaded = load_settings(path)
    assert reloaded.keycloak_url == "https://sso.example.org/realms/Infra"
    assert reloaded.keycloak_client_id == "another-client"

    environment.sign_in()
    client = _create_client(environment)
    assert "ISIS" in client.get("/").text
    tokens = environment.fake_gitlab.get_keycloak_issued_tokens()
    assert len(tokens) == 2
    for file_ in (environment.settings_path, environment.catalog_cache.path):
        text = file_.read_text(encoding="utf-8")
        assert len(text) > 0
        for token_ in tokens:
            assert token_ not in text


def test_022_the_sign_out_revokes_and_forgets_the_keycloak_tokens(
    environment: Environment,
) -> None:
    environment.sign_in()
    session = environment.keycloak_keeper.session
    assert session is not None
    refresh_token = session.tokens.refresh_token
    assert refresh_token is not None
    name = get_token_secret_name(
        environment.fake_gitlab.keycloak_url, KEYCLOAK_SECRET_NAME_PREFIX
    )
    assert environment.keycloak_store.get(name) is not None

    response = _create_client(environment).post("/sign-out")

    assert response.status_code == 303
    assert environment.keycloak_keeper.session is None
    assert refresh_token in environment.fake_gitlab.keycloak_revoked_tokens
    assert environment.keycloak_store.get(name) is None


def test_023_the_cache_of_version_1_is_not_read(tmp_path: Path) -> None:
    cache = CatalogCache(tmp_path / "catalog.json")
    cache.save(
        CachedCatalog(
            gitlab_url="https://gitlab.example.org",
            projects_root="demo",
            username=USERNAME,
            display_name=DISPLAY_NAME,
            email=EMAIL,
            saved_at=time.time(),
            projects=(
                CatalogProject(
                    identifier="1",
                    title="ISIS",
                    display_path="satellites/isis",
                    description="",
                    clone_url="https://gitlab.example.org/demo/isis.git",
                    role=CatalogRole.AUTHOR,
                ),
            ),
        )
    )
    assert cache.load() is not None
    content = json.loads(cache.path.read_text(encoding="utf-8"))
    assert content["version"] == 2

    content["version"] = 1
    cache.path.write_text(json.dumps(content), encoding="utf-8")

    assert cache.load() is None


def test_024_a_failed_revocation_does_not_change_the_error(
    fake_gitlab: FakeGitLab, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_gitlab.keycloak_username = "someone"

    def revoke(*arguments: Any, **keywords: Any) -> bool:
        del arguments, keywords
        raise RuntimeError("revocation failed")

    monkeypatch.setattr(oidc_keycloak, "revoke_keycloak_token", revoke)

    with pytest.raises(OAuthError, match="is not the one of your projects"):
        _sign_in(
            fake_gitlab,
            gitlab_user=GitLabUser(USERNAME, DISPLAY_NAME, "other@example.org"),
        )


@pytest.mark.parametrize(
    ("claims", "email"),
    [
        ({"email_verified": True}, EMAIL),
        ({"email_verified": False}, ""),
        ({"email_verified": "true"}, ""),
        ({}, ""),
    ],
)
def test_025_the_address_counts_only_when_keycloak_verified_it(
    claims: Dict[str, Any], email: str
) -> None:
    user = create_keycloak_user(
        {"preferred_username": "someone", "email": EMAIL, **claims}
    )

    assert user is not None
    assert user.email == email
    assert is_same_user(GitLabUser("other", "Other", EMAIL), user) is (
        email != ""
    )


def test_026_a_fresh_list_is_not_served_without_a_keycloak_session(
    environment: Environment, clock: Clock
) -> None:
    environment.sign_in()
    assert "ISIS" in _create_client(environment).get("/").text
    assert environment.catalog_cache.load() is not None
    # The launch found the session of GitLab and none of Keycloak.
    empty_keycloak_keeper = create_keycloak_keeper(
        MemorySecretStore(), use_timer=False, clock=clock
    )

    reading = read_catalog(
        load_settings(environment.settings_path),
        keeper=environment.keeper,
        keycloak=empty_keycloak_keeper,
        cache=environment.catalog_cache,
        identity=DesktopIdentity(USERNAME, DISPLAY_NAME),
        is_cache_used=True,
    )

    assert reading.is_sign_in_required
    assert reading.projects == []
    empty_keycloak_keeper.close()


def test_027_offline_with_a_session_that_keycloak_refuses_asks_the_sign_in(
    environment: Environment, clock: Clock
) -> None:
    environment.sign_in()
    assert "ISIS" in _create_client(environment).get("/").text
    gitlab_session = environment.keeper.session
    assert gitlab_session is not None
    # GitLab cannot be reached, and Keycloak answers that the session is over.
    offline_keeper = TokenKeeper(
        MemorySecretStore(),
        use_timer=False,
        clock=clock,
        refresh=_fail_to_refresh,
    )
    offline_keeper.adopt(
        gitlab_url=environment.fake_gitlab.url,
        client_id=CLIENT_ID,
        session=gitlab_session,
    )
    environment.fake_gitlab.keycloak_refresh_mode = REFRESH_INVALID_GRANT
    clock.now += 7200 + 10

    reading = read_catalog(
        load_settings(environment.settings_path),
        keeper=offline_keeper,
        keycloak=environment.keycloak_keeper,
        cache=environment.catalog_cache,
        identity=DesktopIdentity(USERNAME, DISPLAY_NAME),
        is_cache_used=True,
    )

    assert offline_keeper.status is SignInStatus.OFFLINE
    assert reading.is_sign_in_required
    assert reading.projects == []
    assert not reading.is_last_known
    offline_keeper.close()


def test_028_offline_with_a_session_that_keycloak_keeps_gives_the_last_list(
    environment: Environment, clock: Clock
) -> None:
    environment.sign_in()
    client = _create_client(environment)
    assert "ISIS" in client.get("/").text
    environment.fake_gitlab.stop()
    clock.now += 7200 + 10

    page = client.get("/").text

    assert environment.keeper.status is SignInStatus.OFFLINE
    assert environment.keycloak_keeper.session is not None
    assert 'data-testid="catalog-last-known"' in page
    assert "ISIS" in page


def _fail_to_refresh(**keywords: Any) -> GitLabTokens:
    del keywords
    raise OAuthError("The network is down.")
