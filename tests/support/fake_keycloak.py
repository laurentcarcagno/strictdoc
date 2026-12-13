"""A small HTTP server that answers like the parts of Keycloak that we use."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, unquote, urlparse

SECRET = "s3cret"


class FakeKeycloak:
    def __init__(
        self,
        users: List[Dict[str, Any]],
        groups: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    ) -> None:
        # The accounts of the realm; `groups` goes from the path of a group
        # (without the leading "/") to the accounts that are in it.
        self.users = users
        self.groups = groups if groups is not None else {}
        self.tokens_issued = 0
        self.user_requests = 0
        self.group_requests = 0
        self.member_requests = 0
        self.down = False
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                pass

            def _send(self, status: int, body: Any) -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self) -> None:
                if outer.down:
                    self._send(503, {})
                    return
                length = int(self.headers.get("Content-Length", 0))
                form = parse_qs(self.rfile.read(length).decode())
                if (
                    self.path != "/realms/infra/protocol/openid-connect/token"
                    or form.get("client_secret") != [SECRET]
                    or form.get("grant_type") != ["client_credentials"]
                ):
                    self._send(401, {"error": "unauthorized_client"})
                    return
                outer.tokens_issued += 1
                self._send(200, {"access_token": "tok", "expires_in": 300})

            def do_GET(self) -> None:
                if outer.down:
                    self._send(503, {})
                    return
                url = urlparse(self.path)
                if self.headers.get("Authorization") != "Bearer tok":
                    self._send(401, {})
                    return
                realm = "/admin/realms/infra"
                query = parse_qs(url.query)
                if url.path == f"{realm}/users":
                    outer.user_requests += 1
                    first = int(query["first"][0])
                    size = int(query["max"][0])
                    self._send(200, outer.users[first : first + size])
                    return
                by_path = f"{realm}/group-by-path/"
                if url.path.startswith(by_path):
                    outer.group_requests += 1
                    path = unquote(url.path[len(by_path) :]).strip("/")
                    if path not in outer.groups:
                        self._send(404, {"error": "Group path not found"})
                        return
                    self._send(200, {"id": f"id:{path}", "path": f"/{path}"})
                    return
                if url.path.startswith(f"{realm}/groups/") and (
                    url.path.endswith("/members")
                ):
                    outer.member_requests += 1
                    identifier = unquote(url.path.split("/")[-2])
                    members = outer.groups.get(identifier[len("id:") :])
                    if members is None:
                        self._send(404, {})
                        return
                    first = int(query["first"][0])
                    size = int(query["max"][0])
                    self._send(200, members[first : first + size])
                    return
                self._send(404, {})

        self._server = HTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True
        )

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def __enter__(self) -> "FakeKeycloak":
        self._thread.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self._server.shutdown()
        self._server.server_close()
