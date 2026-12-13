"""
The sign-in of the user to Keycloak, by the OpenID Connect authorization code
flow, chained to the sign-in to GitLab.

The flow follows RFC 6749, RFC 7636 (PKCE) and RFC 8252, like oauth_gitlab.py,
with a public client and no secret. The window goes to Keycloak right after
GitLab, with "prompt=none": when the user has a session in the browser (the
sign-in to GitLab opened it), Keycloak calls back with a code at once, and the
user sees no page. Without a session, the application asks again once with
the sign-in page of Keycloak.

The access token gives the groups of the user, and so his roles. The token is
never written in a message, a log or a representation of an object.
"""

import base64
import json
import threading
import time
import urllib.parse
from typing import Any, Callable, Dict, Optional, Tuple

from strictdoc.features.desktop.oauth_gitlab import (
    MAXIMUM_PENDING_SIGN_INS,
    STATE_LIFETIME_SECONDS,
    GitLabSession,
    GitLabTokens,
    GitLabUser,
    OAuthError,
    PendingSignIn,
    PendingSignIns,
    create_code_challenge,
    parse_tokens,
    request_json,
    revoke_token_at,
)
from strictdoc.features.desktop.secret_store import SecretStore
from strictdoc.features.desktop.settings import DesktopSettings
from strictdoc.features.desktop.token_store import TokenKeeper
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.project_catalog.registry import GITLAB_PROVIDER_NAME

# The path that Keycloak calls back, on the loopback address of the home
# server. Keycloak accepts any port for a loopback address (RFC 8252, 7.3).
KEYCLOAK_CALLBACK_PATH = "/__desktop/oidc/callback"
# "offline_access" gives a refresh token that outlives the session of the
# browser of Keycloak (the test Keycloak accepts it for the client).
OIDC_SCOPES = "openid offline_access"
KEYCLOAK_SECRET_NAME_PREFIX = "keycloak/"
# Keycloak gives access tokens of 300 s: the renewal comes 60 s before.
KEYCLOAK_RENEWAL_MARGIN_SECONDS = 60.0
# The errors of a silent authorization that ask for the sign-in page
# (OpenID Connect Core 1.0, 3.1.2.6).
SILENT_SIGN_IN_ERRORS = frozenset(
    {
        "login_required",
        "interaction_required",
        "consent_required",
        "account_selection_required",
    }
)

_OPENID_CONNECT_PATH = "/protocol/openid-connect"


def is_keycloak_configured(settings: DesktopSettings) -> bool:
    """Tell whether the address of the realm and the client are both given."""
    return (
        len(settings.keycloak_url.strip()) > 0
        and len(settings.keycloak_client_id.strip()) > 0
    )


def is_keycloak_used(settings: DesktopSettings) -> bool:
    """
    Tell whether the roles come from Keycloak: the catalog of the settings is
    the one of GitLab and Keycloak is configured. The simulated catalog never
    uses it: its roles come from its file.
    """
    return (
        settings.catalog_provider == GITLAB_PROVIDER_NAME
        and is_keycloak_configured(settings)
    )


def is_same_keycloak(first_url: str, second_url: str) -> bool:
    """
    Tell whether two addresses name the same realm: the scheme and the host
    are compared without the case, the name of the realm with it.
    """
    return _get_realm_key(first_url) == _get_realm_key(second_url)


def create_keycloak_redirect_uri(port: int) -> str:
    """The callback address of the home server that listens on the port."""
    return f"http://127.0.0.1:{port}{KEYCLOAK_CALLBACK_PATH}"


def build_keycloak_authorization_url(
    *,
    keycloak_url: str,
    client_id: str,
    redirect_uri: str,
    state: str,
    code_challenge: str,
    is_silent: bool,
) -> str:
    """
    The address of the authorization page of the realm. A silent request
    (prompt=none) never shows a page: Keycloak calls back with a code, or with
    an error when the user must sign in.
    """
    parameters = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": OIDC_SCOPES,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    if is_silent:
        parameters["prompt"] = "none"
    query = urllib.parse.urlencode(parameters)
    return f"{_get_endpoint(keycloak_url, 'auth')}?{query}"


def exchange_keycloak_code(
    pending: PendingSignIn,
    code: str,
    *,
    clock: Callable[[], float] = time.time,
) -> GitLabTokens:
    """
    Give the code and the code verifier to Keycloak, and get the tokens.
    Raise OAuthError.
    """
    answer = request_json(
        _get_endpoint(pending.gitlab_url, "token"),
        data=urllib.parse.urlencode(
            {
                "grant_type": "authorization_code",
                "client_id": pending.client_id,
                "code": code,
                "redirect_uri": pending.redirect_uri,
                "code_verifier": pending.code_verifier,
            }
        ).encode("ascii"),
        access_token=None,
        server_url=pending.gitlab_url,
    )
    return parse_tokens(answer, clock)


def refresh_keycloak_tokens(
    *,
    gitlab_url: str,
    client_id: str,
    refresh_token: str,
    clock: Callable[[], float] = time.time,
) -> GitLabTokens:
    """
    Give the refresh token to Keycloak and get new tokens. The parameter
    gitlab_url holds the address of the realm: it is what TokenKeeper passes.
    Raise OAuthRejectedError when Keycloak refuses the refresh token (the
    session of the browser ended), and OAuthError for any other failure.
    """
    answer = request_json(
        _get_endpoint(gitlab_url, "token"),
        data=urllib.parse.urlencode(
            {
                "grant_type": "refresh_token",
                "client_id": client_id,
                "refresh_token": refresh_token,
            }
        ).encode("ascii"),
        access_token=None,
        server_url=gitlab_url,
    )
    return parse_tokens(answer, clock)


def revoke_keycloak_token(
    *, gitlab_url: str, client_id: str, token: str
) -> bool:
    """
    Tell Keycloak that the token is not used any more (RFC 7009). It returns
    True when Keycloak accepted, and never raises.
    """
    return revoke_token_at(
        _get_endpoint(gitlab_url, "revoke"), client_id=client_id, token=token
    )


def read_token_claims(token: str) -> Dict[str, Any]:
    """
    The claims of a JWT: its middle part, decoded. A token that is damaged in
    any way gives {}: it never raises and logs nothing.

    The signature is not verified. The token comes straight from the token
    point of the realm of the settings, in HTTPS, to the application itself
    (OpenID Connect Core 3.1.3.7, point 6), and the control of the roles is on
    the client side (the risk E-05 accepts): a user who changes the token in
    his own keyring only gives himself a role on his own computer.
    """
    parts = token.split(".")
    if len(parts) != 3:
        return {}
    payload = parts[1]
    try:
        claims = json.loads(
            base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        )
    except (ValueError, RecursionError):
        # Bad base64, bad UTF-8 and bad JSON are all ValueError.
        return {}
    return claims if isinstance(claims, dict) else {}


def get_token_groups(access_token: str) -> Tuple[str, ...]:
    """
    The groups that the access token lists, in their order, with their full
    path. The choice of the groups that count is made by the role service. The
    groups are never logged.
    """
    groups = read_token_claims(access_token).get("groups")
    if not isinstance(groups, list):
        return ()
    return tuple(group_ for group_ in groups if isinstance(group_, str))


def create_keycloak_user(claims: Dict[str, Any]) -> Optional[GitLabUser]:
    """
    The user that the claims name, or None without a user name. The address
    is kept only when the token says that Keycloak verified it: an address
    that anyone could write does not tell who the user is.
    """
    username = claims.get("preferred_username")
    if not isinstance(username, str) or len(username) == 0:
        return None
    name = claims.get("name")
    email = claims.get("email")
    return GitLabUser(
        username=username,
        display_name=name if isinstance(name, str) and name != "" else username,
        email=email
        if isinstance(email, str) and claims.get("email_verified") is True
        else "",
    )


def is_same_user(gitlab_user: GitLabUser, keycloak_user: GitLabUser) -> bool:
    """
    Tell whether the two sign-ins are of one person: the same user name, or
    the same address, without the case. The Keycloak user has an address only
    when the token verified it (create_keycloak_user).
    """
    if gitlab_user.username.casefold() == keycloak_user.username.casefold():
        return True
    return (
        len(gitlab_user.email) > 0
        and len(keycloak_user.email) > 0
        and gitlab_user.email.casefold() == keycloak_user.email.casefold()
    )


def create_keycloak_keeper(
    secret_store: SecretStore,
    *,
    clock: Callable[[], float] = time.time,
    use_timer: bool = True,
) -> TokenKeeper:
    """
    The keeper of the Keycloak session: the record is under "keycloak/<host>"
    in the SecretStore, and the tokens are renewed with Keycloak.
    """
    return TokenKeeper(
        secret_store,
        clock=clock,
        refresh=refresh_keycloak_tokens,
        revoke=revoke_keycloak_token,
        margin_seconds=KEYCLOAK_RENEWAL_MARGIN_SECONDS,
        use_timer=use_timer,
        secret_name_prefix=KEYCLOAK_SECRET_NAME_PREFIX,
    )


class KeycloakSignIn:
    """
    The sign-ins to Keycloak that wait for their callback. A silent one that
    Keycloak refuses can be started again with the sign-in page, once.
    """

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.time,
        session_listener: Optional[
            Callable[[PendingSignIn, GitLabSession], None]
        ] = None,
    ) -> None:
        self._clock: Callable[[], float] = clock
        # Called with each session that a sign-in gives: it keeps the tokens.
        self._session_listener: Optional[
            Callable[[PendingSignIn, GitLabSession], None]
        ] = session_listener
        self._pending_sign_ins: PendingSignIns = PendingSignIns(clock=clock)
        # The states of the silent sign-ins, with their start.
        self._silent_states: Dict[str, float] = {}
        self._lock: threading.Lock = threading.Lock()

    def start(
        self, *, settings: DesktopSettings, port: int, is_silent: bool
    ) -> str:
        """
        Prepare a sign-in and return the address of the authorization page.
        Raise OAuthError when the settings are not complete.
        """
        if not is_keycloak_configured(settings):
            raise OAuthError(
                gettext(
                    "The sign-in settings are incomplete: the address of the "
                    "server and the OAuth application are needed."
                )
            )
        pending = self._pending_sign_ins.create(
            gitlab_url=settings.keycloak_url.strip(),
            client_id=settings.keycloak_client_id.strip(),
            redirect_uri=create_keycloak_redirect_uri(port),
        )
        if is_silent:
            self._note_silent_state(pending.state)
        return build_keycloak_authorization_url(
            keycloak_url=pending.gitlab_url,
            client_id=pending.client_id,
            redirect_uri=pending.redirect_uri,
            state=pending.state,
            code_challenge=create_code_challenge(pending.code_verifier),
            is_silent=is_silent,
        )

    def is_valid_state(self, state: str) -> bool:
        return self._pending_sign_ins.is_valid_state(state)

    def refuse(self, state: str) -> bool:
        """
        Keycloak called back with an error: the sign-in is over. It returns
        True when the sign-in was a silent one and was still waiting.
        """
        pending = self._pending_sign_ins.take(state)
        return self._take_silent_state(state) and pending is not None

    def complete(
        self, *, state: str, code: str, gitlab_user: Optional[GitLabUser]
    ) -> GitLabSession:
        """
        Finish the sign-in of the state with the code that Keycloak gave, for
        the user who is signed in to GitLab. Raise OAuthError.
        """
        pending = self._pending_sign_ins.take(state)
        self._take_silent_state(state)
        if pending is None:
            raise OAuthError(
                gettext(
                    "The sign-in is not valid or has expired. Start it again."
                )
            )
        if gitlab_user is None:
            raise OAuthError(gettext("The sign-in has ended. Sign in again."))
        tokens = exchange_keycloak_code(pending, code, clock=self._clock)
        try:
            keycloak_user = self._check_tokens(pending, tokens, gitlab_user)
        except OAuthError:
            # No offline session stays open in Keycloak for tokens that
            # nothing keeps.
            self._revoke_tokens(pending, tokens)
            raise
        session = GitLabSession(tokens=tokens, user=keycloak_user)
        if self._session_listener is not None:
            self._session_listener(pending, session)
        return session

    def _check_tokens(
        self,
        pending: PendingSignIn,
        tokens: GitLabTokens,
        gitlab_user: GitLabUser,
    ) -> GitLabUser:
        """
        The user of the tokens, when they are for this realm, this application
        and the user who is signed in to GitLab. Raise OAuthError.
        """
        claims = read_token_claims(tokens.access_token)
        is_expected = (
            claims.get("iss") == _normalize_url(pending.gitlab_url)
            and claims.get("azp") == pending.client_id
        )
        if not is_expected:
            raise OAuthError(
                gettext(
                    "The sign-in server gave a token for another application."
                )
            )
        keycloak_user = create_keycloak_user(claims)
        if keycloak_user is None:
            raise OAuthError(
                gettext("The server did not tell who the user is.")
            )
        if not is_same_user(gitlab_user, keycloak_user):
            raise OAuthError(
                gettext(
                    "The account of this sign-in (%(keycloak)s) is not the one "
                    "of your projects (%(gitlab)s). Sign out, then sign in "
                    "again."
                )
                % {
                    "keycloak": keycloak_user.username,
                    "gitlab": gitlab_user.username,
                }
            )
        return keycloak_user

    @staticmethod
    def _revoke_tokens(pending: PendingSignIn, tokens: GitLabTokens) -> None:
        """
        Revoke the tokens of a refused sign-in. A failure changes nothing for
        the caller, and nothing of it is kept: it could hold a token.
        """
        for token_ in (tokens.refresh_token, tokens.access_token):
            if token_ is None or token_ == "":
                continue
            try:
                revoke_keycloak_token(
                    gitlab_url=pending.gitlab_url,
                    client_id=pending.client_id,
                    token=token_,
                )
            except Exception:  # noqa: BLE001
                continue

    def _note_silent_state(self, state: str) -> None:
        now = self._clock()
        with self._lock:
            for old_state_ in [
                state_
                for state_, started_at_ in self._silent_states.items()
                if now - started_at_ >= STATE_LIFETIME_SECONDS
            ]:
                del self._silent_states[old_state_]
            while len(self._silent_states) >= MAXIMUM_PENDING_SIGN_INS:
                del self._silent_states[next(iter(self._silent_states))]
            self._silent_states[state] = now

    def _take_silent_state(self, state: str) -> bool:
        with self._lock:
            started_at = self._silent_states.pop(state, None)
        return (
            started_at is not None
            and self._clock() - started_at < STATE_LIFETIME_SECONDS
        )


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/")


def _get_realm_key(url: str) -> str:
    parts = urllib.parse.urlsplit(url.strip())
    return (
        f"{parts.scheme.lower()}://{parts.netloc.lower()}"
        f"{parts.path.rstrip('/')}"
    )


def _get_endpoint(keycloak_url: str, name: str) -> str:
    return f"{_normalize_url(keycloak_url)}{_OPENID_CONNECT_PATH}/{name}"
