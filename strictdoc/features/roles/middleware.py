"""
The ASGI middleware that decides who is acting for every request and every
WebSocket connection, before any route runs.

Three modes (project option ``auth_mode``):

- ``none`` (default): no login in front of the server; every request gets the
  anonymous principal. This is how the server behaves without this feature.
- ``proxy``: the server runs behind oauth2-proxy. A request is served only if
  it comes from a trusted proxy network and carries the identity headers;
  anything else is refused with 401, including static files and the page
  routes. The role comes from the groups of the user, decided by
  role_service: by a function that the server gives (group_role, the
  projects of a registry), or by the option ``roles`` (a server with one
  project).
- ``desktop``: the server belongs to the desktop application, which knows who
  is signed in. It gives a function that returns the principal (or None when
  nobody is signed in: the request is refused like in the proxy mode). The mode
  needs that function: no project file and no environment variable can switch a
  server to it.
"""

import ipaddress
import json
from dataclasses import replace
from typing import (
    Any,
    Awaitable,
    Callable,
    Dict,
    List,
    Mapping,
    Optional,
    Sequence,
)

from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.roles.principal import (
    CURRENT_ROLE,
    Principal,
    PrincipalProvider,
    principal_from_headers,
)
from strictdoc.features.roles.role_service import get_configured_role
from strictdoc.features.roles.roles import validate_roles

AUTH_MODE_NONE = "none"
AUTH_MODE_PROXY = "proxy"
AUTH_MODE_DESKTOP = "desktop"
AUTH_MODES = (AUTH_MODE_NONE, AUTH_MODE_PROXY, AUTH_MODE_DESKTOP)

Scope = Dict[str, Any]
Receive = Callable[[], Awaitable[Dict[str, Any]]]
Send = Callable[[Dict[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

_ANY_NETWORK = Sequence[ipaddress.IPv4Network | ipaddress.IPv6Network]


def parse_networks(cidrs: Sequence[str]) -> List[Any]:
    """The networks of a list of CIDR strings; raises ValueError on a bad one."""
    return [ipaddress.ip_network(cidr_, strict=False) for cidr_ in cidrs]


class PrincipalMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        auth_mode: str = AUTH_MODE_NONE,
        trusted_proxies: Sequence[str] = (),
        roles: Optional[Mapping[str, Sequence[str]]] = None,
        group_role: Optional[Callable[[Sequence[str]], Optional[str]]] = None,
        principal_provider: Optional[PrincipalProvider] = None,
    ) -> None:
        if auth_mode not in AUTH_MODES:
            raise ValueError(
                f"Invalid auth_mode '{auth_mode}'. Use one of {AUTH_MODES}."
            )
        if auth_mode == AUTH_MODE_DESKTOP and principal_provider is None:
            raise ValueError(
                "auth_mode 'desktop' needs a function that gives the "
                "principal: only the desktop application provides one."
            )
        networks = parse_networks(trusted_proxies)
        if auth_mode == AUTH_MODE_PROXY and len(networks) == 0:
            raise ValueError(
                "auth_mode 'proxy' needs trusted_proxies, the networks that "
                "oauth2-proxy connects from."
            )
        self._roles = validate_roles(roles or {})
        if (
            auth_mode == AUTH_MODE_PROXY
            and len(self._roles) == 0
            and group_role is None
        ):
            raise ValueError(
                "auth_mode 'proxy' needs roles (the groups of each role) or "
                "a function that gives the role of the groups."
            )
        self.app = app
        self.auth_mode = auth_mode
        self._networks = networks
        # The role that the groups of the user give in this project.
        self._group_role = group_role
        self._principal_provider = principal_provider

    async def __call__(
        self, scope: Scope, receive: Receive, send: Send
    ) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        principal = self._principal(scope)
        if principal is None:
            await self._refuse(scope, send)
            return
        scope.setdefault("state", {})["principal"] = principal
        token = CURRENT_ROLE.set(principal.role)
        try:
            await self.app(scope, receive, send)
        finally:
            CURRENT_ROLE.reset(token)

    def _principal(self, scope: Scope) -> Optional[Principal]:
        if self.auth_mode == AUTH_MODE_NONE:
            return Principal.anonymous()
        if self.auth_mode == AUTH_MODE_DESKTOP:
            # The provider is not None: the constructor checked it. The
            # same function serves the requests and the WebSocket connections.
            assert self._principal_provider is not None
            return self._principal_provider()
        if not self._is_trusted_peer(scope.get("client")):
            return None
        headers = {
            name_.decode("latin-1").lower(): value_.decode("latin-1")
            for name_, value_ in scope.get("headers", [])
        }
        principal = principal_from_headers(headers)
        if principal is None:
            return None
        if self._group_role is not None:
            role = self._group_role(principal.groups)
        else:
            role = get_configured_role(principal.groups, self._roles)
        return replace(principal, role=role)

    def _is_trusted_peer(self, client: Optional[Any]) -> bool:
        if client is None:
            return False
        try:
            address = ipaddress.ip_address(client[0])
        except ValueError:
            return False
        if address.version == 6 and address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        return any(address in network_ for network_ in self._networks)

    @staticmethod
    async def _refuse(scope: Scope, send: Send) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 4401})
            return
        body = json.dumps(
            {"detail": gettext("Authentication required.")}
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
