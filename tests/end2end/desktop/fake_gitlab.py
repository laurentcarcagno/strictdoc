"""
A small HTTP server that answers like the parts of GitLab that the sign-in of
the desktop application uses: the authorization page, the token endpoint, the
revocation endpoint and the user of the API.

It answers like a Keycloak realm too, under "/realms/test" (one server, so
that the tests that sign in to GitLab pass with no change): the authorization
point with "prompt=none", a sign-in page, the token point with tokens that are
JWTs whose "groups" claim lists the groups of the user, and the revocation
point. The groups come from the test or, by default, from the access levels of
the projects.

It creates folders (groups) and projects too, for the application that creates
a project: they need a token with the scope "api", which is the one that the
test gives to a creation and to nothing else. The projects it creates have a
bare repository on the disk, under repositories_root, so that the first
sending of the application goes to it.

It follows what the test GitLab does (see D2-0): a registered application, a
loopback callback address with any port, and, once the user is signed in to
GitLab, an authorization page that answers 200 with a page whose script sets
window.location to the callback address. It is not a 302 redirect.
"""

import base64
import hashlib
import html
import http.client
import json
import os
import re
import secrets
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qs, unquote, urlencode, urlparse

from git import Repo

CLIENT_ID = "fake-desktop-application"
USERNAME = "jdupont"
DISPLAY_NAME = "Jeanne Dupont"
EMAIL = "jeanne.dupont@example.org"
USER_ID = 4242
# The account of a token that another user gave (see other_user_scopes).
OTHER_USERNAME = "mmartin"
OTHER_USER_ID = 4343
CALLBACK_PATH = "/__desktop/oauth/callback"
# The group of the catalog and its identifier.
GROUP_PATH = "demo"
GROUP_ID = 7

# The Keycloak realm of the fake, and its public client.
KEYCLOAK_REALM_PATH = "/realms/test"
KEYCLOAK_CLIENT_ID = "strictdoc-desktop"
KEYCLOAK_CALLBACK_PATH = "/__desktop/oidc/callback"
# The groups of the real token of the test Keycloak that name no project.
OTHER_GROUPS = ("/infra-admins", "/kb-isis")
KEYCLOAK_TOKEN_SECONDS = 300

# GitLab access levels.
GUEST = 10
REPORTER = 20
DEVELOPER = 30
MAINTAINER = 40

# What the authorization page does.
MODE_GRANT = "grant"
# The user refuses on the page of GitLab.
MODE_DENY = "deny"
# The callback carries a state that the application did not send.
MODE_WRONG_STATE = "wrong_state"

# What the token endpoint does with a refresh token.
REFRESH_GRANT = "grant"
# GitLab refuses the refresh token: {"error": "invalid_grant"}.
REFRESH_INVALID_GRANT = "invalid_grant"

# What the catalog (the projects of the group) answers.
CATALOG_GRANT = "grant"
# The server cannot answer: 503.
CATALOG_UNAVAILABLE = "unavailable"
# The server refuses the user: 403.
CATALOG_FORBIDDEN = "forbidden"

# What the creation of a project does.
CREATE_GRANT = "grant"
# The server refuses the project: 403. The folders are made.
CREATE_FORBIDDEN = "forbidden"
# The server makes the project and its repository, then answers 503.
CREATE_LOST_ANSWER = "lost_answer"
# The server makes the project but not its repository: the first sending fails
# until create_missing_repositories().
CREATE_MISSING_REPOSITORY = "missing_repository"

# What the revocation endpoint does.
REVOKE_GRANT = "grant"
# GitLab does not answer well: 503.
REVOKE_FAIL = "fail"


_KEYCLOAK_AUTH_PATH = KEYCLOAK_REALM_PATH + "/protocol/openid-connect/auth"
_KEYCLOAK_TOKEN_PATH = KEYCLOAK_REALM_PATH + "/protocol/openid-connect/token"
_KEYCLOAK_REVOKE_PATH = KEYCLOAK_REALM_PATH + "/protocol/openid-connect/revoke"
_KEYCLOAK_LOGIN_PATH = KEYCLOAK_REALM_PATH + "/login"


class FakeGitLab:
    """
    The server runs in a thread. The attributes tell what a test needs to
    check afterwards: the requests that the server got, the tokens it issued.
    """

    def __init__(self) -> None:
        self.mode: str = MODE_GRANT
        # The authorization requests that were accepted (their query).
        self.authorization_requests: List[Dict[str, str]] = []
        # The forms that the token endpoint received, without the code.
        self.token_requests: List[Dict[str, str]] = []
        # The forms of the renewals, without the refresh token.
        self.refresh_requests: List[Dict[str, str]] = []
        # The forms of the revocations, without the token, and the tokens that
        # they revoked. With revoke_mode REVOKE_FAIL, GitLab answers 503.
        self.revoke_requests: List[Dict[str, str]] = []
        self.revoked_tokens: List[str] = []
        self.revoke_mode: str = REVOKE_GRANT
        self.user_request_count: int = 0
        # The addresses that /api/v4/user gives. A user who keeps the primary
        # address private gets an empty "email".
        self.user_email: str = EMAIL
        self.public_email: str = ""
        self.commit_email: str = ""
        # The projects of the group: their GitLab data, and the access level
        # that the user has on each. A project with no level is not listed.
        self.projects: Dict[int, Dict[str, Any]] = {}
        self.access_levels: Dict[int, int] = {}
        self.project_request_count: int = 0
        # With another mode than CATALOG_GRANT, the requests for the projects
        # of the group are refused, and counted here.
        self.catalog_mode: str = CATALOG_GRANT
        self.refused_catalog_count: int = 0
        # The scope of each access token that the server gave.
        self.token_scopes: Dict[str, str] = {}
        # The folder where the bare repositories of the created projects are:
        # the address of a project is file://<folder>/<full path>.git.
        self.repositories_root: Optional[str] = None
        # The folder of the bare repositories that the server gives over HTTP
        # (read only): <folder>/<path>.git is at <url>/<path>.git. None: no
        # Git over HTTP. The requests that reached the Git part are counted.
        self.git_root: Optional[str] = None
        self.git_request_count: int = 0
        # The folders under the root, by their lower-case path, and the path
        # as it was written, by number.
        self.groups: Dict[str, int] = {}
        self._group_paths: Dict[int, str] = {}
        self._next_id: int = 1000
        self.creation_mode: str = CREATE_GRANT
        # For a token whose scope is in this set, /api/v4/user names another
        # user.
        self.other_user_scopes: Set[str] = set()
        # What the creations did, in order.
        self.created_group_paths: List[str] = []
        self.created_project_paths: List[str] = []
        # The tokens that came with a request that creates, accepted or not.
        self.creation_tokens: List[str] = []
        self._missing_repositories: List[str] = []
        # The life of the access tokens that the server gives, in seconds.
        self.expires_in: int = 7200
        self.refresh_mode: str = REFRESH_GRANT
        # The Keycloak side. The groups of the token: the ones that the test
        # gives, else computed when the token is issued from access_levels.
        self.keycloak_groups: Optional[List[str]] = None
        # Whether the user has a session at the realm: None follows GitLab (a
        # session once an authorization of GitLab was granted).
        self.keycloak_has_session: Optional[bool] = None
        self.keycloak_username: str = USERNAME
        # Whether the token says that Keycloak verified the address.
        self.keycloak_email_verified: bool = True
        # The authorization requests that were accepted (their query).
        self.keycloak_authorization_requests: List[Dict[str, str]] = []
        self.keycloak_login_page_count: int = 0
        self.keycloak_refresh_mode: str = REFRESH_GRANT
        # With CATALOG_UNAVAILABLE, the token point answers 503.
        self.keycloak_mode: str = CATALOG_GRANT
        self.keycloak_revoked_tokens: List[str] = []
        self.keycloak_expires_in: int = KEYCLOAK_TOKEN_SECONDS
        self._is_keycloak_logged_in: bool = False
        self._is_gitlab_granted: bool = False
        self._keycloak_codes: Dict[str, Dict[str, str]] = {}
        self._keycloak_refresh_tokens: Set[str] = set()
        self._keycloak_given: Set[str] = set()
        self._refresh_tokens: Set[str] = set()
        # code -> the authorization request that issued it.
        self._codes: Dict[str, Dict[str, str]] = {}
        self._access_tokens: List[str] = []
        # Every token ever given, revoked or not.
        self._given: Set[str] = set()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                pass

            def do_GET(self) -> None:
                url = urlparse(self.path)
                if outer.git_root is not None and ".git/" in url.path:
                    outer.handle_git(self)
                    return
                query = {
                    name_: values_[0]
                    for name_, values_ in parse_qs(url.query).items()
                }
                if url.path == "/oauth/authorize":
                    outer.handle_authorize(self, query)
                elif url.path == _KEYCLOAK_AUTH_PATH:
                    outer.handle_keycloak_authorize(self, query)
                elif url.path == "/api/v4/user":
                    outer.handle_user(self)
                elif url.path.startswith("/api/v4/groups/"):
                    # The raw path: "/groups/<id>/projects" is not a group
                    # that is named "projects".
                    outer.handle_group(self, url.path, query)
                elif url.path.startswith("/api/v4/projects/"):
                    outer.handle_project(self, url.path)
                else:
                    outer.send_text(self, 404, "Not found")

            def do_POST(self) -> None:
                url = urlparse(self.path)
                if outer.git_root is not None and ".git/" in url.path:
                    # Before the body is read: it is binary.
                    outer.handle_git(self)
                    return
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length).decode("utf-8")
                if "application/json" in self.headers.get("Content-Type", ""):
                    # python-gitlab sends JSON.
                    payload = json.loads(body) if body != "" else {}
                    if url.path == "/api/v4/groups":
                        outer.handle_create_group(self, payload)
                    elif url.path == "/api/v4/projects":
                        outer.handle_create_project(self, payload)
                    else:
                        outer.send_text(self, 404, "Not found")
                    return
                form = {
                    name_: values_[0]
                    for name_, values_ in parse_qs(body).items()
                }
                if url.path == _KEYCLOAK_TOKEN_PATH:
                    outer.handle_keycloak_token(self, form)
                elif url.path == _KEYCLOAK_REVOKE_PATH:
                    outer.handle_keycloak_revoke(self, form)
                elif url.path == _KEYCLOAK_LOGIN_PATH:
                    outer.handle_keycloak_login(self, form)
                elif url.path == "/oauth/token":
                    outer.handle_token(self, form)
                elif url.path == "/oauth/revoke":
                    outer.handle_revoke(self, form)
                else:
                    outer.send_text(self, 404, "Not found")

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True
        )
        self._is_stopped: bool = False

    @property
    def port(self) -> int:
        port: int = self._server.server_address[1]
        return port

    @property
    def url(self) -> str:
        """
        The address of the fake GitLab. The name "localhost" and not the
        address 127.0.0.1: for the browser it is another site than the home
        server, as the real GitLab is, so the callback arrives without the
        SameSite=Strict cookie of the home server.
        """
        return f"http://localhost:{self.port}"

    @property
    def keycloak_url(self) -> str:
        """The address of the realm of the fake Keycloak."""
        return self.url + KEYCLOAK_REALM_PATH

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        """Stop the server. A test can stop it before the end of its block."""
        if self._is_stopped:
            return
        self._is_stopped = True
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(10)

    def __enter__(self) -> "FakeGitLab":
        self.start()
        return self

    def __exit__(self, *arguments: Any) -> None:
        self.stop()

    def handle_git(self, handler: BaseHTTPRequestHandler) -> None:
        """
        Git over HTTP, to read: a password that is an access token that the
        server gave and did not revoke, else 401. A push is refused (403).
        """
        assert self.git_root is not None
        self.git_request_count += 1
        body = _read_body(handler)
        header = handler.headers.get("Authorization", "")
        password = ""
        if header.startswith("Basic "):
            try:
                decoded = base64.b64decode(header[len("Basic ") :]).decode(
                    "utf-8"
                )
            except ValueError:
                decoded = ""
            password = decoded.partition(":")[2]
        if password == "" or password not in self._access_tokens:
            handler.send_response(401)
            handler.send_header("WWW-Authenticate", 'Basic realm="git"')
            handler.send_header("Content-Length", "0")
            handler.end_headers()
            return
        url = urlparse(handler.path)
        if "git-receive-pack" in url.path or "git-receive-pack" in url.query:
            self.send_text(handler, 403, "Read only")
            return
        environment = {
            "PATH": os.environ.get("PATH", ""),
            "GIT_PROJECT_ROOT": self.git_root,
            "GIT_HTTP_EXPORT_ALL": "1",
            "REQUEST_METHOD": handler.command,
            "PATH_INFO": unquote(url.path),
            "QUERY_STRING": url.query,
            "CONTENT_TYPE": handler.headers.get("Content-Type", ""),
            "CONTENT_LENGTH": str(len(body)),
            "REMOTE_ADDR": "127.0.0.1",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
        encoding = handler.headers.get("Content-Encoding")
        if encoding is not None:
            environment["HTTP_CONTENT_ENCODING"] = encoding
        result = subprocess.run(
            ["git", "http-backend"],
            input=body,
            env=environment,
            capture_output=True,
            check=False,
            timeout=60,
        )
        raw_headers, _, content = result.stdout.partition(b"\r\n\r\n")
        status = 200
        headers: Dict[str, str] = {}
        for line_ in raw_headers.decode("utf-8").splitlines():
            name_, _, value_ = line_.partition(":")
            if name_.lower() == "status":
                status = int(value_.strip().split(" ", 1)[0])
            else:
                headers[name_] = value_.strip()
        handler.send_response(status)
        for name_, value_ in headers.items():
            handler.send_header(name_, value_)
        handler.send_header("Content-Length", str(len(content)))
        handler.end_headers()
        handler.wfile.write(content)

    def handle_authorize(
        self, handler: BaseHTTPRequestHandler, query: Dict[str, str]
    ) -> None:
        redirect_uri = query.get("redirect_uri", "")
        parts = urlparse(redirect_uri)
        # GitLab: the host and the path must be the registered ones, and any
        # port goes for a loopback address.
        if (
            query.get("client_id") != CLIENT_ID
            or parts.scheme != "http"
            or parts.hostname != "127.0.0.1"
            or parts.path != CALLBACK_PATH
            or query.get("response_type") != "code"
            or query.get("code_challenge_method") != "S256"
            or len(query.get("code_challenge", "")) == 0
            or len(query.get("state", "")) == 0
        ):
            self.send_text(
                handler,
                400,
                "The authorization request is not valid: "
                "the redirect URI included is not valid.",
            )
            return
        self.authorization_requests.append(dict(query))
        if self.mode != MODE_DENY:
            # The sign-in opened the session of the realm in the browser.
            self._is_gitlab_granted = True
        if self.mode == MODE_DENY:
            parameters = {"error": "access_denied", "state": query["state"]}
        else:
            code = secrets.token_urlsafe(24)
            self._codes[code] = dict(query)
            parameters = {
                "code": code,
                "state": "forged"
                if self.mode == MODE_WRONG_STATE
                else query["state"],
            }
        target = f"{redirect_uri}?{urlencode(parameters)}"
        body = (
            "<!DOCTYPE html><html><body><h1>Redirecting</h1>"
            f'<a href="{target}">Click here to redirect</a>'
            f'<script>window.location = "{target}";</script>'
            "</body></html>"
        )
        self.send_text(handler, 200, body, content_type="text/html")

    def handle_token(
        self, handler: BaseHTTPRequestHandler, form: Dict[str, str]
    ) -> None:
        if form.get("grant_type") == "refresh_token":
            self.handle_refresh(handler, form)
            return
        self.token_requests.append(
            {name_: value_ for name_, value_ in form.items() if name_ != "code"}
        )
        # A code works once.
        request = self._codes.pop(form.get("code", ""), None)
        if (
            request is None
            or form.get("grant_type") != "authorization_code"
            or form.get("client_id") != CLIENT_ID
            or form.get("redirect_uri") != request["redirect_uri"]
            or self._create_challenge(form.get("code_verifier", ""))
            != request["code_challenge"]
        ):
            self.send_json(handler, 400, {"error": "invalid_grant"})
            return
        self.send_json(handler, 200, self._create_tokens(request["scope"]))

    def handle_refresh(
        self, handler: BaseHTTPRequestHandler, form: Dict[str, str]
    ) -> None:
        self.refresh_requests.append(
            {
                name_: value_
                for name_, value_ in form.items()
                if name_ != "refresh_token"
            }
        )
        refresh_token = form.get("refresh_token", "")
        # Like GitLab: a refresh token works once, the answer gives the next.
        if (
            self.refresh_mode == REFRESH_INVALID_GRANT
            or form.get("client_id") != CLIENT_ID
            or refresh_token not in self._refresh_tokens
        ):
            self.send_json(handler, 400, {"error": "invalid_grant"})
            return
        self._refresh_tokens.discard(refresh_token)
        self.send_json(handler, 200, self._create_tokens("read_user"))

    def handle_revoke(
        self, handler: BaseHTTPRequestHandler, form: Dict[str, str]
    ) -> None:
        self.revoke_requests.append(
            {
                name_: value_
                for name_, value_ in form.items()
                if name_ != "token"
            }
        )
        if self.revoke_mode == REVOKE_FAIL:
            self.send_json(handler, 503, {"error": "unavailable"})
            return
        token = form.get("token", "")
        self.revoked_tokens.append(token)
        # Like GitLab: a token that is revoked does not work any more.
        if token in self._access_tokens:
            self._access_tokens.remove(token)
        self._refresh_tokens.discard(token)
        self.send_json(handler, 200, {})

    def handle_keycloak_authorize(
        self, handler: BaseHTTPRequestHandler, query: Dict[str, str]
    ) -> None:
        redirect_uri = query.get("redirect_uri", "")
        parts = urlparse(redirect_uri)
        if (
            query.get("client_id") != KEYCLOAK_CLIENT_ID
            or parts.scheme != "http"
            or parts.hostname != "127.0.0.1"
            or parts.path != KEYCLOAK_CALLBACK_PATH
            or query.get("response_type") != "code"
            or query.get("code_challenge_method") != "S256"
            or len(query.get("code_challenge", "")) == 0
            or len(query.get("state", "")) == 0
            or "openid" not in query.get("scope", "").split()
        ):
            self.send_text(handler, 400, "Invalid parameter: redirect_uri")
            return
        self.keycloak_authorization_requests.append(dict(query))
        if self._has_keycloak_session():
            self._redirect_to_callback(handler, query)
        elif query.get("prompt") == "none":
            self._redirect(
                handler,
                f"{redirect_uri}?"
                + urlencode(
                    {"error": "login_required", "state": query["state"]}
                ),
            )
        else:
            self.keycloak_login_page_count += 1
            fields = "".join(
                f'<input type="hidden" name="{html.escape(name_)}" '
                f'value="{html.escape(value_)}"/>'
                for name_, value_ in query.items()
            )
            self.send_text(
                handler,
                200,
                "<!DOCTYPE html><html><body><h1>Sign in</h1>"
                f'<form method="post" action="{self.keycloak_url}/login">'
                f"{fields}"
                '<button type="submit" data-testid="fake-keycloak-sign-in">'
                "Sign in</button></form></body></html>",
                content_type="text/html",
            )

    def handle_keycloak_login(
        self, handler: BaseHTTPRequestHandler, form: Dict[str, str]
    ) -> None:
        self._is_keycloak_logged_in = True
        self._redirect_to_callback(handler, form)

    def handle_keycloak_token(
        self, handler: BaseHTTPRequestHandler, form: Dict[str, str]
    ) -> None:
        if self.keycloak_mode == CATALOG_UNAVAILABLE:
            self.send_json(handler, 503, {"error": "unavailable"})
            return
        if form.get("grant_type") == "refresh_token":
            refresh_token = form.get("refresh_token", "")
            # A refresh token works once, the answer gives the next.
            if (
                self.keycloak_refresh_mode == REFRESH_INVALID_GRANT
                or form.get("client_id") != KEYCLOAK_CLIENT_ID
                or refresh_token not in self._keycloak_refresh_tokens
            ):
                self.send_json(
                    handler,
                    400,
                    {
                        "error": "invalid_grant",
                        "error_description": "Session not active",
                    },
                )
                return
            self._keycloak_refresh_tokens.discard(refresh_token)
            self.send_json(handler, 200, self._create_keycloak_tokens())
            return
        # A code works once.
        request = self._keycloak_codes.pop(form.get("code", ""), None)
        if (
            request is None
            or form.get("grant_type") != "authorization_code"
            or form.get("client_id") != KEYCLOAK_CLIENT_ID
            or form.get("redirect_uri") != request["redirect_uri"]
            or self._create_challenge(form.get("code_verifier", ""))
            != request["code_challenge"]
        ):
            self.send_json(handler, 400, {"error": "invalid_grant"})
            return
        self.send_json(handler, 200, self._create_keycloak_tokens())

    def handle_keycloak_revoke(
        self, handler: BaseHTTPRequestHandler, form: Dict[str, str]
    ) -> None:
        token = form.get("token", "")
        self.keycloak_revoked_tokens.append(token)
        self._keycloak_refresh_tokens.discard(token)
        self.send_json(handler, 200, {})

    def get_keycloak_issued_tokens(self) -> Set[str]:
        """Every access token and refresh token that Keycloak gave."""
        return set(self._keycloak_given)

    def get_issued_tokens(self) -> Set[str]:
        """Every access token and refresh token that this server gave."""
        return set(self._access_tokens) | self._refresh_tokens | self._given

    def _has_keycloak_session(self) -> bool:
        if self._is_keycloak_logged_in:
            return True
        if self.keycloak_has_session is not None:
            return self.keycloak_has_session
        return self._is_gitlab_granted

    def _redirect_to_callback(
        self, handler: BaseHTTPRequestHandler, request: Dict[str, str]
    ) -> None:
        code = secrets.token_urlsafe(24)
        self._keycloak_codes[code] = dict(request)
        self._redirect(
            handler,
            f"{request['redirect_uri']}?"
            + urlencode({"code": code, "state": request["state"]}),
        )

    def _get_keycloak_groups(self) -> List[str]:
        if self.keycloak_groups is not None:
            return list(self.keycloak_groups)
        groups: List[str] = []
        for id_, project_ in sorted(self.projects.items()):
            level = self.access_levels.get(id_, 0)
            suffix = (
                "admins"
                if level >= MAINTAINER
                else "authors"
                if level >= DEVELOPER
                else "readers"
                if level >= REPORTER
                else None
            )
            if suffix is None:
                continue
            path = project_["path_with_namespace"][len(GROUP_PATH) + 1 :]
            groups.append(f"/strictdoc/{path}/{suffix}")
        return groups + list(OTHER_GROUPS)

    def _create_keycloak_tokens(self) -> Dict[str, Any]:
        now = int(time.time())
        claims = {
            "iss": self.keycloak_url,
            "azp": KEYCLOAK_CLIENT_ID,
            "aud": "account",
            "sub": "00000000-0000-0000-0000-000000004242",
            "iat": now,
            "exp": now + self.keycloak_expires_in,
            "preferred_username": self.keycloak_username,
            "name": DISPLAY_NAME,
            "email": EMAIL,
            "email_verified": self.keycloak_email_verified,
            "groups": self._get_keycloak_groups(),
        }
        access_token = create_jwt(claims)
        refresh_token = secrets.token_urlsafe(24)
        self._keycloak_refresh_tokens.add(refresh_token)
        self._keycloak_given.update((access_token, refresh_token))
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": self.keycloak_expires_in,
            "refresh_token": refresh_token,
            "scope": "openid offline_access profile email",
        }

    @staticmethod
    def _redirect(handler: BaseHTTPRequestHandler, location: str) -> None:
        handler.send_response(302)
        handler.send_header("Location", location)
        handler.send_header("Content-Length", "0")
        handler.end_headers()

    def _create_tokens(self, scope: str) -> Dict[str, Any]:
        access_token = secrets.token_urlsafe(24)
        refresh_token = secrets.token_urlsafe(24)
        self._access_tokens.append(access_token)
        self._refresh_tokens.add(refresh_token)
        self._given.update((access_token, refresh_token))
        self.token_scopes[access_token] = scope
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": self.expires_in,
            "refresh_token": refresh_token,
            "scope": scope,
            "created_at": 0,
        }

    def add_project(
        self,
        project_id: int,
        name: str,
        clone_url: str,
        access_level: int,
        *,
        subgroup: str = "",
    ) -> None:
        """A project of the group, with the access level of the user."""
        path = "/".join(
            part_ for part_ in (GROUP_PATH, subgroup, name.lower()) if part_
        )
        self.projects[project_id] = {
            "id": project_id,
            "name": name,
            "path_with_namespace": path,
            "description": "",
            "http_url_to_repo": clone_url,
            "archived": False,
        }
        self.access_levels[project_id] = access_level

    def add_group(self, path: str) -> int:
        """
        A folder of projects under the root, given with its whole path (for
        example "demo/Satellites"). It returns its number. The server finds a
        path without the case.
        """
        assert path.lower().startswith(GROUP_PATH + "/"), path
        key = path.lower()
        if key not in self.groups:
            self._next_id += 1
            self.groups[key] = self._next_id
            self._group_paths[self._next_id] = path
        return self.groups[key]

    def create_missing_repositories(self) -> None:
        """Make the bare repositories that the mode left out."""
        for path_ in self._missing_repositories:
            self._create_bare_repository(path_)
        self._missing_repositories.clear()

    def handle_group(
        self,
        handler: BaseHTTPRequestHandler,
        path: str,
        query: Dict[str, str],
    ) -> None:
        """
        GET /api/v4/groups/<path or id> and /api/v4/groups/<id>/projects, with
        the filter min_access_level, as python-gitlab asks them. The path is
        the raw one, with its encoded slashes.
        """
        if not self._has_good_token(handler):
            self.send_json(handler, 401, {"message": "401 Unauthorized"})
            return
        if self.catalog_mode != CATALOG_GRANT:
            self.refused_catalog_count += 1
            self._send_catalog_refusal(handler)
            return
        parts = path[len("/api/v4/groups/") :].split("/")
        group = self._find_group(unquote(parts[0]))
        if group is None:
            self.send_json(handler, 404, {"message": "404 Group Not Found"})
            return
        if len(parts) == 1:
            self.send_json(
                handler, 200, {"id": group[0], "full_path": group[1]}
            )
            return
        self.project_request_count += 1
        minimum = int(query.get("min_access_level", "0"))
        # The root lists every project, as it always did; a folder under it
        # lists the projects that are inside it.
        prefix = f"{group[1].lower()}/"
        listed = [
            project_
            for id_, project_ in sorted(self.projects.items())
            if id_ in self.access_levels
            and self.access_levels[id_] >= minimum
            and (
                group[0] == GROUP_ID
                or project_["path_with_namespace"].lower().startswith(prefix)
            )
        ]
        data = json.dumps(listed).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(data)))
        handler.send_header("X-Page", "1")
        handler.send_header("X-Total-Pages", "1")
        handler.send_header("X-Total", str(len(listed)))
        handler.end_headers()
        handler.wfile.write(data)

    def handle_project(
        self, handler: BaseHTTPRequestHandler, path: str
    ) -> None:
        """GET /api/v4/projects/<path or id>."""
        if not self._has_good_token(handler):
            self.send_json(handler, 401, {"message": "401 Unauthorized"})
            return
        if self.catalog_mode != CATALOG_GRANT:
            self._send_catalog_refusal(handler)
            return
        project = self._find_project(unquote(path[len("/api/v4/projects/") :]))
        if project is None:
            self.send_json(handler, 404, {"message": "404 Project Not Found"})
            return
        self.send_json(handler, 200, project)

    def handle_create_group(
        self, handler: BaseHTTPRequestHandler, payload: Dict[str, Any]
    ) -> None:
        """POST /api/v4/groups: a folder of projects."""
        if not self._accept_creation(handler):
            return
        parent = self._find_group(str(payload.get("parent_id", "")))
        if parent is None:
            self.send_json(handler, 404, {"message": "404 Group Not Found"})
            return
        path = f"{parent[1]}/{payload.get('path', '')}"
        if path.lower() in self.groups or self._find_project(path) is not None:
            self._send_taken(handler)
            return
        group_id = self.add_group(path)
        self.created_group_paths.append(path)
        self.send_json(
            handler, 201, {"id": group_id, "full_path": path, "name": path}
        )

    def handle_create_project(
        self, handler: BaseHTTPRequestHandler, payload: Dict[str, Any]
    ) -> None:
        """POST /api/v4/projects: a project, with a bare repository."""
        if not self._accept_creation(handler):
            return
        if self.creation_mode == CREATE_FORBIDDEN:
            self.send_json(handler, 403, {"message": "403 Forbidden"})
            return
        namespace = self._find_group(str(payload.get("namespace_id", "")))
        if namespace is None:
            self.send_json(handler, 404, {"message": "404 Namespace Not Found"})
            return
        path = f"{namespace[1]}/{payload.get('path', '')}"
        if self._find_project(path) is not None or path.lower() in self.groups:
            self._send_taken(handler)
            return
        self._next_id += 1
        project_id = self._next_id
        if self.repositories_root is not None:
            address = f"file://{self.repositories_root}/{path}.git"
        else:
            address = f"{self.url}/{path}.git"
        project = {
            "id": project_id,
            "name": payload.get("name", ""),
            "path": payload.get("path", ""),
            "path_with_namespace": path,
            "description": "",
            "http_url_to_repo": address,
            "archived": False,
            "creator_id": USER_ID,
        }
        self.projects[project_id] = project
        self.access_levels[project_id] = MAINTAINER
        self.created_project_paths.append(path)
        if self.creation_mode == CREATE_MISSING_REPOSITORY:
            self._missing_repositories.append(path)
        else:
            self._create_bare_repository(path)
        if self.creation_mode == CREATE_LOST_ANSWER:
            self.send_json(handler, 503, {"message": "503 Unavailable"})
            return
        self.send_json(handler, 201, project)

    def handle_user(self, handler: BaseHTTPRequestHandler) -> None:
        self.user_request_count += 1
        if not self._has_good_token(handler):
            self.send_json(handler, 401, {"message": "401 Unauthorized"})
            return
        token = self._get_token(handler)
        is_other_user = (
            token is not None
            and self.token_scopes.get(token, "") in self.other_user_scopes
        )
        self.send_json(
            handler,
            200,
            {
                "id": OTHER_USER_ID if is_other_user else USER_ID,
                "username": OTHER_USERNAME if is_other_user else USERNAME,
                "name": DISPLAY_NAME,
                "email": self.user_email,
                "public_email": self.public_email,
                "commit_email": self.commit_email,
            },
        )

    def _has_good_token(self, handler: BaseHTTPRequestHandler) -> bool:
        token = self._get_token(handler)
        return token is not None and token in self._access_tokens

    @staticmethod
    def _get_token(handler: BaseHTTPRequestHandler) -> Optional[str]:
        authorization = handler.headers.get("Authorization", "")
        return (
            authorization[len("Bearer ") :]
            if authorization.startswith("Bearer ")
            else None
        )

    def _accept_creation(self, handler: BaseHTTPRequestHandler) -> bool:
        """
        A request that creates needs a token that this server knows and whose
        scope holds "api". The token is noted whatever the answer is.
        """
        token = self._get_token(handler)
        if token is not None:
            self.creation_tokens.append(token)
        if (
            token is None
            or token not in self._access_tokens
            or "api" not in self.token_scopes.get(token, "").split()
        ):
            self.send_json(handler, 403, {"error": "insufficient_scope"})
            return False
        return True

    def _send_catalog_refusal(self, handler: BaseHTTPRequestHandler) -> None:
        if self.catalog_mode == CATALOG_UNAVAILABLE:
            self.send_json(handler, 503, {"message": "503 Unavailable"})
        else:
            self.send_json(handler, 403, {"message": "403 Forbidden"})

    def _send_taken(self, handler: BaseHTTPRequestHandler) -> None:
        self.send_json(
            handler, 400, {"message": {"path": ["has already been taken"]}}
        )

    def _find_group(self, identifier: str) -> Optional[Tuple[int, str]]:
        """The number and the path of a folder, by its path or its number."""
        key = identifier.lower()
        if key in (GROUP_PATH, str(GROUP_ID)):
            return GROUP_ID, GROUP_PATH
        if key not in self.groups:
            for path_ in self._get_namespace_paths():
                if path_.lower() == key:
                    self.add_group(path_)
        if key in self.groups:
            return self.groups[key], self._group_paths[self.groups[key]]
        for id_, path_ in self._group_paths.items():
            if str(id_) == key:
                return id_, path_
        return None

    def _get_namespace_paths(self) -> List[str]:
        """The folders that the paths of the known projects imply."""
        paths: List[str] = []
        for project_ in self.projects.values():
            parts = project_["path_with_namespace"].split("/")
            for depth_ in range(2, len(parts)):
                paths.append("/".join(parts[:depth_]))
        return paths

    def _find_project(self, identifier: str) -> Optional[Dict[str, Any]]:
        key = identifier.lower()
        for project_ in self.projects.values():
            if key in (
                project_["path_with_namespace"].lower(),
                str(project_["id"]),
            ):
                return project_
        return None

    def _create_bare_repository(self, path: str) -> None:
        assert self.repositories_root is not None
        folder = os.path.join(self.repositories_root, f"{path}.git")
        os.makedirs(folder, exist_ok=True)
        Repo.init(folder, bare=True, initial_branch="main").close()

    @staticmethod
    def send_json(
        handler: BaseHTTPRequestHandler, status: int, body: Dict[str, Any]
    ) -> None:
        FakeGitLab.send_text(
            handler,
            status,
            json.dumps(body),
            content_type="application/json",
        )

    @staticmethod
    def send_text(
        handler: BaseHTTPRequestHandler,
        status: int,
        body: str,
        content_type: str = "text/plain",
    ) -> None:
        data = body.encode("utf-8")
        handler.send_response(status)
        handler.send_header("Content-Type", f"{content_type}; charset=utf-8")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)

    @staticmethod
    def _create_challenge(code_verifier: str) -> str:
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
        return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def create_jwt(claims: Dict[str, Any]) -> str:
    """A token of the shape of a JWT, with a random signature."""
    header = {"alg": "RS256", "typ": "JWT"}
    return ".".join(
        _encode_base64url(part_)
        for part_ in (
            json.dumps(header).encode("utf-8"),
            json.dumps(claims).encode("utf-8"),
            secrets.token_bytes(32),
        )
    )


def follow_keycloak_authorization(url: str) -> Dict[str, str]:
    """
    Ask the authorization page of the fake Keycloak, without following the
    redirect, and return the parameters of the address it gives (the code and
    the state, or the error). A page that answers 200 is an assertion error.
    """
    status, headers, _ = _get(url)
    assert status == 302, f"The authorization answered {status}."
    return _get_query(headers["Location"])


def sign_in_on_keycloak_page(url: str) -> Dict[str, str]:
    """
    Ask the authorization page of the fake Keycloak, which shows its sign-in
    page, and send the form. It returns the parameters of the callback.
    """
    status, _, body = _get(url)
    assert status == 200, f"The authorization answered {status}."
    action = re.search(r'action="([^"]+)"', body)
    assert action is not None
    fields = {
        html.unescape(name_): html.unescape(value_)
        for name_, value_ in re.findall(
            r'<input type="hidden" name="([^"]*)" value="([^"]*)"', body
        )
    }
    parts = urlparse(html.unescape(action.group(1)))
    assert parts.hostname is not None
    connection = http.client.HTTPConnection(parts.hostname, parts.port)
    try:
        connection.request(
            "POST",
            parts.path,
            body=urlencode(fields),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        response = connection.getresponse()
        response.read()
        assert response.status == 302, f"The login answered {response.status}."
        return _get_query(response.getheader("Location", ""))
    finally:
        connection.close()


def _read_body(handler: BaseHTTPRequestHandler) -> bytes:
    """The body of a request of Git: binary, and perhaps cut in chunks."""
    if handler.headers.get("Transfer-Encoding", "").lower() == "chunked":
        chunks = []
        while True:
            size = int(handler.rfile.readline().strip() or b"0", 16)
            if size == 0:
                handler.rfile.readline()
                break
            chunks.append(handler.rfile.read(size))
            handler.rfile.readline()
        return b"".join(chunks)
    length = int(handler.headers.get("Content-Length", "0"))
    return handler.rfile.read(length) if length > 0 else b""


def _get(url: str) -> Tuple[int, Dict[str, str], str]:
    parts = urlparse(url)
    assert parts.hostname is not None
    connection = http.client.HTTPConnection(parts.hostname, parts.port)
    try:
        connection.request("GET", f"{parts.path}?{parts.query}")
        response = connection.getresponse()
        body = response.read().decode("utf-8")
        return response.status, dict(response.getheaders()), body
    finally:
        connection.close()


def _get_query(location: str) -> Dict[str, str]:
    return {
        name_: values_[0]
        for name_, values_ in parse_qs(urlparse(location).query).items()
    }


def _encode_base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")
