"""
The session token of the desktop server and the middleware that checks it.
"""

import hmac
import html
import secrets
import threading
from typing import (
    Callable,
    Dict,
    FrozenSet,
    List,
    Mapping,
    Optional,
    Tuple,
)
from urllib.parse import (
    parse_qs,
    parse_qsl,
    urlencode,
    urlsplit,
    urlunsplit,
)

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.i18n.languages import get_language

SESSION_COOKIE_NAME_PREFIX = "strictdoc_desktop_session"
BOOTSTRAP_PATH = "/__desktop/start"
BOOTSTRAP_CODE_PARAMETER = "code"
# The page of a project that a start can lead to, by a key of START_PAGES. The
# bootstrap path reads it from the query of the request.
START_PAGE_PARAMETER = "page"
# The closed list of the pages that a start leads to. The home screen names a
# page by its key; the path is one of this list, never a value of a request,
# so the redirection of the bootstrap cannot be turned to another address.
START_PAGES: Dict[str, str] = {
    # The comments of the project.
    "comments": "/comments",
    # The comparison of the editions.
    "versions": "/diff",
}

# The name of the attribute of the state of an application that lists its
# public paths: a dictionary from a path to a PublicPathChecker.
PUBLIC_PATHS_STATE_NAME = "desktop_public_paths"

_TOKEN_BYTES = 32
_FORBIDDEN_BODY = b"Forbidden\n"


# Tells, from the query of a request, whether the request may reach a public
# path without the session cookie.
PublicPathChecker = Callable[[Dict[str, List[str]]], bool]


def with_start_page(url: str, page: str) -> str:
    """
    The address of a project that leads to a page of START_PAGES. A page that
    is not in the list (the empty one too) leaves the address as it is.

    The address of the bootstrap gets the key of the page in its query: the
    bootstrap redirects to the path of the page. Any other address is the
    one of a window that has its cookie: it gets the path of the page.
    """
    if page not in START_PAGES:
        return url
    parts = urlsplit(url)
    if parts.path == BOOTSTRAP_PATH:
        query = [
            (name_, value_)
            for name_, value_ in parse_qsl(parts.query, keep_blank_values=True)
            if name_ != START_PAGE_PARAMETER
        ]
        query.append((START_PAGE_PARAMETER, page))
        return urlunsplit(parts._replace(query=urlencode(query)))
    return urlunsplit((parts.scheme, parts.netloc, START_PAGES[page], "", ""))


def get_session_cookie_name(port: int) -> str:
    """
    A cookie jar is shared by all the ports of an address. A name per port
    keeps the cookie of one desktop server from replacing the cookie of
    another, when the application keeps several servers open.
    """
    return f"{SESSION_COOKIE_NAME_PREFIX}_{port}"


class SessionCredentials:
    """
    The two secrets of one run of the desktop server.

    The session token goes to the window in a cookie. The bootstrap code is the
    only way to get that cookie and works once.
    """

    def __init__(self, *, token: str, bootstrap_code: str) -> None:
        assert token != bootstrap_code
        self.token: str = token
        self._bootstrap_code: str = bootstrap_code
        # True once any code has been used: the window has had the cookie.
        self._bootstrap_code_used: bool = False
        # True when the current code was used and works no more.
        self._is_bootstrap_code_spent: bool = False
        self._lock: threading.Lock = threading.Lock()
        # Called once, when the code is used: the window has the cookie.
        self.bootstrap_listener: Optional[Callable[[], None]] = None

    @classmethod
    def create(cls) -> "SessionCredentials":
        return cls(
            token=secrets.token_urlsafe(_TOKEN_BYTES),
            bootstrap_code=secrets.token_urlsafe(_TOKEN_BYTES),
        )

    @property
    def bootstrap_code(self) -> str:
        return self._bootstrap_code

    @property
    def is_bootstrap_code_used(self) -> bool:
        """True once a window has used the code and has the session cookie."""
        with self._lock:
            return self._bootstrap_code_used

    def renew_bootstrap_code(self) -> str:
        """
        Make a new bootstrap code, for a window that lost its cookie (the user
        signed out and the window forgot its cookies). The old code is void,
        the token stays.
        """
        code = secrets.token_urlsafe(_TOKEN_BYTES)
        with self._lock:
            self._bootstrap_code = code
            self._is_bootstrap_code_spent = False
        return code

    def is_token(self, candidate: str) -> bool:
        return hmac.compare_digest(
            candidate.encode("utf-8"), self.token.encode("utf-8")
        )

    def consume_bootstrap_code(self, candidate: str) -> bool:
        """True once for the right code, then false for every code."""
        with self._lock:
            is_right_code = hmac.compare_digest(
                candidate.encode("utf-8"), self._bootstrap_code.encode("utf-8")
            )
            if not is_right_code or self._is_bootstrap_code_spent:
                return False
            self._is_bootstrap_code_spent = True
            is_first_use = not self._bootstrap_code_used
            self._bootstrap_code_used = True
            listener = self.bootstrap_listener if is_first_use else None
        if listener is not None:
            listener()
        return True


_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class DesktopSessionMiddleware:
    """
    A pure ASGI middleware: it refuses every request that does not come from
    the window of the application.

    - The Host header must name the address of the server (a defense against
      DNS rebinding).
    - A request with the bootstrap code gets the session cookie.
    - A GET request to a public path passes without the cookie when the
      checker of that path accepts its query. The sign-in to GitLab needs it:
      the cookie is SameSite=Strict, so the browser does not send it when
      GitLab calls back the window from another site.
    - Any other request needs the session cookie.
    - A request that changes something and names its origin (a browser always
      does) must name this server: a page of another port cannot use the cookie.
    - A WebSocket must name this server as its origin, and is refused without
      the header.

    It covers the HTTP requests and the WebSocket connections.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        credentials: SessionCredentials,
        port: int,
        allowed_hosts: FrozenSet[str],
        public_paths: Optional[Mapping[str, PublicPathChecker]] = None,
    ) -> None:
        self.app: ASGIApp = app
        self.public_paths: Mapping[str, PublicPathChecker] = (
            public_paths if public_paths is not None else {}
        )
        self.cookie_name: str = get_session_cookie_name(port)
        self.credentials: SessionCredentials = credentials
        self.allowed_hosts: FrozenSet[str] = frozenset(
            host_.lower() for host_ in allowed_hosts
        )

    async def __call__(
        self, scope: Scope, receive: Receive, send: Send
    ) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        header_pairs: List[Tuple[bytes, bytes]] = list(scope["headers"])
        if not self._has_allowed_host(header_pairs):
            await self._refuse(scope, send)
            return

        if scope["type"] == "http" and scope["path"] == BOOTSTRAP_PATH:
            await self._bootstrap(scope, send)
            return

        if not self._has_allowed_origin(scope, header_pairs):
            await self._refuse(scope, send)
            return

        if not self._has_session_cookie(header_pairs) and not (
            self._is_accepted_public_request(scope)
        ):
            if scope["type"] == "http" and scope["path"] in self.public_paths:
                await self._refuse_public_path(send)
            else:
                await self._refuse(scope, send)
            return

        await self.app(scope, receive, send)

    def _is_accepted_public_request(self, scope: Scope) -> bool:
        if scope["type"] != "http" or scope["method"] != "GET":
            return False
        checker = self.public_paths.get(scope["path"])
        if checker is None:
            return False
        query = parse_qs(scope["query_string"].decode("latin-1"))
        return checker(query)

    def _has_allowed_host(
        self, header_pairs: List[Tuple[bytes, bytes]]
    ) -> bool:
        hosts = [value_ for name_, value_ in header_pairs if name_ == b"host"]
        if len(hosts) != 1:
            return False
        return hosts[0].decode("latin-1").strip().lower() in self.allowed_hosts

    def _has_allowed_origin(
        self, scope: Scope, header_pairs: List[Tuple[bytes, bytes]]
    ) -> bool:
        """
        A request that changes something comes from a page of this server.
        The cookie is SameSite=Strict, but the browser does not tell the ports
        of an address apart: a page of another program on this computer
        would send the cookie too. The header Origin that the browser adds to
        such a request names the page, so it must be this server. A request
        without the header does not come from a page of a browser.

        A WebSocket is open to the same attack, and no request method makes it
        safe: its handshake must name this server in the header Origin, and a
        handshake without the header is refused.
        """
        is_websocket = scope["type"] == "websocket"
        if not is_websocket and (
            scope["type"] != "http" or scope["method"] in _SAFE_METHODS
        ):
            return True
        origins = [
            value_.decode("latin-1").strip().lower()
            for name_, value_ in header_pairs
            if name_ == b"origin"
        ]
        if len(origins) == 0:
            return not is_websocket
        return len(origins) == 1 and origins[0] in {
            f"http://{host_}" for host_ in self.allowed_hosts
        }

    def _has_session_cookie(
        self, header_pairs: List[Tuple[bytes, bytes]]
    ) -> bool:
        for name_, value_ in header_pairs:
            if name_ != b"cookie":
                continue
            for cookie_ in value_.decode("latin-1").split(";"):
                cookie_name, _, cookie_value = cookie_.strip().partition("=")
                if cookie_name == self.cookie_name and (
                    self.credentials.is_token(cookie_value)
                ):
                    return True
        return False

    async def _bootstrap(self, scope: Scope, send: Send) -> None:
        code: Optional[str] = None
        query: Dict[str, List[str]] = {}
        if scope["method"] == "GET":
            query = parse_qs(scope["query_string"].decode("latin-1"))
            codes = query.get(BOOTSTRAP_CODE_PARAMETER, [])
            if len(codes) == 1:
                code = codes[0]
        if code is None or not self.credentials.consume_bootstrap_code(code):
            await self._refuse(scope, send)
            return
        cookie = (
            f"{self.cookie_name}={self.credentials.token}; "
            "HttpOnly; SameSite=Strict; Path=/"
        )
        # Only a path of the closed list: a key that is unknown or given
        # twice leads home.
        pages = query.get(START_PAGE_PARAMETER, [])
        location = (
            START_PAGES[pages[0]]
            if len(pages) == 1 and pages[0] in START_PAGES
            else "/"
        )
        start_message: Message = {
            "type": "http.response.start",
            "status": 303,
            "headers": [
                (b"location", location.encode("ascii")),
                (b"set-cookie", cookie.encode("latin-1")),
                (b"cache-control", b"no-store"),
                (b"content-length", b"0"),
            ],
        }
        await send(start_message)
        await send({"type": "http.response.body", "body": b""})

    @staticmethod
    async def _refuse_public_path(send: Send) -> None:
        """
        Refuse a request to a public path that the checker did not accept: a
        sign-in that expired, or a callback that is not one. The window shows
        the answer, so it is a short page with the way back to the home
        screen. The page holds nothing of the request or of the server.
        """
        body = _create_expired_page().encode("utf-8")
        start_message: Message = {
            "type": "http.response.start",
            "status": 403,
            "headers": [
                (b"content-type", b"text/html; charset=utf-8"),
                (b"content-length", str(len(body)).encode("ascii")),
                (b"cache-control", b"no-store"),
            ],
        }
        await send(start_message)
        await send({"type": "http.response.body", "body": body})

    @staticmethod
    async def _refuse(scope: Scope, send: Send) -> None:
        if scope["type"] == "websocket":
            # Before the handshake is accepted, this answers with HTTP 403.
            await send({"type": "websocket.close", "code": 1008})
            return
        refused_message: Message = {
            "type": "http.response.start",
            "status": 403,
            "headers": [
                (b"content-type", b"text/plain; charset=utf-8"),
                (b"content-length", str(len(_FORBIDDEN_BODY)).encode("ascii")),
                (b"cache-control", b"no-store"),
            ],
        }
        await send(refused_message)
        await send({"type": "http.response.body", "body": _FORBIDDEN_BODY})


def _create_expired_page() -> str:
    message = gettext("The sign-in has expired or is no longer valid.")
    return (
        f'<!DOCTYPE html><html lang="{html.escape(get_language())}"><head>'
        '<meta charset="utf-8"/><title>StrictDoc</title></head><body>'
        '<p data-testid="expired-sign-in">'
        f"{html.escape(message)}"
        "</p>"
        '<p><a href="/" data-testid="back-to-home">'
        f"{html.escape(gettext('Back to the home screen'))}"
        "</a></p></body></html>"
    )
