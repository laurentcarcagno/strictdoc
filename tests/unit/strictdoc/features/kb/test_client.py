import contextlib
import json
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, Iterator, List, Optional

import pytest

from strictdoc.features.kb.client import (
    NO_USER_TOKEN_MESSAGE,
    KBClient,
    KBError,
    KBHttpError,
    Opener,
)
from tests.support.kb_fixture import CITATION, make_kb_config


class Server:
    """Records the requests and answers like the token endpoint and the MCP server."""

    def __init__(self, expires_in=3600, is_error=False, status_error=None):
        self.requests = []
        self.expires_in = expires_in
        self.is_error = is_error
        self.status_error = status_error

    def __call__(self, request, timeout):  # noqa: ARG002
        self.requests.append(request)
        if request.full_url.endswith("/token"):
            return json.dumps(
                {
                    "access_token": f"tok{len(self.requests)}",
                    "expires_in": self.expires_in,
                }
            ).encode()
        if self.status_error:
            raise KBHttpError(self.status_error)
        message = json.loads(request.data)
        if message["method"] == "tools/list":
            return json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "tools": [
                            {"name": "search"},
                            {"name": "get_requirement"},
                            {"name": "secret_tool"},
                        ]
                    },
                }
            ).encode()
        body = (
            {
                "content_kind": "error",
                "request_id": "r9",
                "message": "no such requirement",
            }
            if self.is_error
            else {
                "content_kind": "documentary-data",
                "request_id": "r9",
                "citations": [CITATION],
                "warnings": ["draft edition"],
                "truncated": False,
                "result": {"text": "The OBC shall boot."},
            }
        )
        return json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(body)}],
                    "isError": self.is_error,
                },
            }
        ).encode()


def _client(server, **kwargs):
    return KBClient(
        make_kb_config(**kwargs),
        environment={"KB_CLIENT_SECRET": "s3cret"},
        opener=server,
    )


def _calls(server):
    return [r for r in server.requests if not r.full_url.endswith("/token")]


def test_001_a_call_carries_the_token_and_the_person():
    server = Server()
    result = _client(server).call(
        "get_requirement",
        {"req_id": "X-1"},
        user="anna",
        groups=["kb-isis", "t-authors"],
    )
    assert result.ok and result.data["text"] == "The OBC shall boot."
    assert result.request_id == "r9" and result.warnings == ["draft edition"]
    assert result.citations[0]["doc_ref"] == CITATION["doc_ref"]
    request = _calls(server)[0]
    assert request.full_url == "http://kb.internal/mcp"
    headers = {k.lower(): v for k, v in request.header_items()}
    assert headers["authorization"] == "Bearer tok1"
    assert headers["x-on-behalf-of"] == "anna"
    assert headers["x-on-behalf-of-groups"] == "kb-isis,t-authors"
    token_request = server.requests[0]
    form = urllib.parse.parse_qs(token_request.data.decode())
    assert form["grant_type"] == ["client_credentials"]
    assert form["client_id"] == ["strictdoc-kb"] and form["client_secret"] == [
        "s3cret"
    ]


def test_002_the_token_is_kept_until_it_expires():
    server = Server()
    clock = [0.0]
    client = KBClient(
        make_kb_config(),
        environment={"KB_CLIENT_SECRET": "x"},
        opener=server,
        clock=lambda: clock[0],
    )
    for _ in range(3):
        client.call("search", {"query": "a"}, user="anna", groups=[])
    assert sum(r.full_url.endswith("/token") for r in server.requests) == 1
    clock[0] = 4000.0
    client.call("search", {"query": "a"}, user="anna", groups=[])
    assert sum(r.full_url.endswith("/token") for r in server.requests) == 2


def test_003_a_tool_outside_the_allow_list_is_never_sent():
    server = Server()
    with pytest.raises(KBError, match="not allowed"):
        _client(server, tools=["search"]).call(
            "get_requirement", {"req_id": "X"}, user="anna", groups=[]
        )
    assert _calls(server) == []


def test_004_the_list_of_tools_is_limited_to_the_allow_list():
    names = [
        t["name"]
        for t in _client(
            Server(), tools=["search", "get_requirement"]
        ).tool_definitions(user="anna", groups=[])
    ]
    assert names == ["search", "get_requirement"]


def test_005_an_error_of_the_tool_is_a_result_not_an_exception():
    result = _client(Server(is_error=True)).call(
        "get_requirement", {"req_id": "X"}, user="anna", groups=[]
    )
    assert not result.ok and "no such requirement" in result.message


def test_006_the_secret_is_needed():
    client = KBClient(make_kb_config(), environment={}, opener=Server())
    with pytest.raises(KBError, match="KB_CLIENT_SECRET"):
        client.call("search", {"query": "a"}, user="anna", groups=[])


def test_007_a_refusal_of_the_server_is_an_error():
    with pytest.raises(KBError, match="403"):
        _client(Server(status_error=403)).call(
            "search", {}, user="anna", groups=[]
        )


def test_008_missions_are_read_even_if_the_tool_is_not_in_the_list():
    class Missions(Server):
        def __call__(self, request, timeout):  # noqa: ARG002
            if (
                request.full_url.endswith("/mcp")
                and json.loads(request.data)["params"]["name"]
                == "list_missions"
            ):
                self.requests.append(request)
                body = {
                    "request_id": "r",
                    "result": {"missions": [{"code": "isis"}]},
                }
                return json.dumps(
                    {
                        "result": {
                            "content": [
                                {"type": "text", "text": json.dumps(body)}
                            ]
                        }
                    }
                ).encode()
            return super().__call__(request, timeout)

    rows = _client(Missions(), tools=["search"]).missions(
        user="anna", groups=["kb-isis"]
    )
    assert rows == [{"code": "isis"}]
    assert time  # the module is used by the clock default


TOKEN = "user-token-1"
SECOND_TOKEN = "user-token-2"


def _user_client(
    opener: Optional[Opener],
    tokens: Optional[List[Optional[str]]] = None,
    url: str = "https://kb.example",
    **kwargs: Any,
) -> KBClient:
    """A client in the mode of the desktop: the token comes from a function."""
    values = list(tokens if tokens is not None else [TOKEN])

    def get_token() -> Optional[str]:
        return values.pop(0) if len(values) > 1 else values[0]

    return KBClient(
        make_kb_config(
            url=url,
            token_url="",
            access_token=get_token,
            **kwargs,
        ),
        environment={},
        opener=opener,
    )


def _headers(request: urllib.request.Request) -> Dict[str, str]:
    return {k_.lower(): v_ for k_, v_ in request.header_items()}


@contextlib.contextmanager
def _serving(
    handler_class: type[BaseHTTPRequestHandler],
) -> Iterator[HTTPServer]:
    """A real server on the loopback, for the calls of the default opener."""
    server = HTTPServer(("127.0.0.1", 0), handler_class)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _loopback_url(server: HTTPServer) -> str:
    return f"http://127.0.0.1:{server.server_address[1]}"


def test_009_a_user_token_is_sent_as_a_bearer_and_no_token_endpoint_is_called() -> (
    None
):
    server = Server()
    result = _user_client(server).call(
        "get_requirement", {"req_id": "X-1"}, user="anna", groups=["kb-isis"]
    )
    assert result.ok
    assert len(server.requests) == 1
    request = server.requests[0]
    assert request.full_url == "https://kb.example/mcp"
    headers = _headers(request)
    assert headers["authorization"] == f"Bearer {TOKEN}"
    # The identity headers of the protocol go out in this mode too.
    assert headers["x-on-behalf-of"] == "anna"
    assert headers["x-on-behalf-of-groups"] == "kb-isis"
    assert "x-request-id" in headers


def test_010_the_user_token_is_read_again_at_each_call() -> None:
    server = Server()
    client = _user_client(server, tokens=[TOKEN, SECOND_TOKEN])
    client.call("search", {"query": "a"}, user="anna", groups=[])
    client.call("search", {"query": "a"}, user="anna", groups=[])
    assert [
        _headers(request_)["authorization"] for request_ in server.requests
    ] == [
        f"Bearer {TOKEN}",
        f"Bearer {SECOND_TOKEN}",
    ]
    # The client keeps the token nowhere.
    assert TOKEN not in str(vars(client))
    assert SECOND_TOKEN not in str(vars(client))


@pytest.mark.parametrize("token", [None, ""])
def test_011_without_a_user_token_nothing_is_sent(token: Optional[str]) -> None:
    server = Server()
    client = _user_client(server, tokens=[token])
    with pytest.raises(KBError) as raised:
        client.call("search", {"query": "a"}, user="anna", groups=[])
    assert str(raised.value) == NO_USER_TOKEN_MESSAGE
    assert "Sign in again" in str(raised.value)
    assert server.requests == []
    with pytest.raises(KBError):
        client.tool_definitions(user="anna", groups=[])
    assert server.requests == []


@pytest.mark.parametrize("status", [401, 403])
def test_012_a_refused_user_token_asks_to_sign_in_again(status: int) -> None:
    requests: List[urllib.request.Request] = []

    def refuse(request: urllib.request.Request, _timeout: float) -> bytes:
        requests.append(request)
        raise KBHttpError(status)

    with pytest.raises(KBError) as raised:
        _user_client(refuse).call("search", {}, user="anna", groups=[])
    assert f"HTTP {status}" in str(raised.value)
    assert "Sign in again" in str(raised.value)
    assert len(requests) == 1


@pytest.mark.parametrize("status", [401, 403])
def test_012_c_a_real_refusal_asks_to_sign_in_again(status: int) -> None:
    class Refusing(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_: Any) -> None:
            pass

    with _serving(Refusing) as refusing:
        client = _user_client(None, url=_loopback_url(refusing))
        with pytest.raises(KBError) as raised:
            client.call("search", {}, user="anna", groups=[])
    assert str(raised.value) == (
        f"The knowledge base refused your sign-in (HTTP {status}). "
        "Sign in again."
    )
    assert TOKEN not in str(raised.value)


def test_012_b_the_other_statuses_keep_their_message() -> None:
    def fail(_request: urllib.request.Request, _timeout: float) -> bytes:
        raise KBHttpError(500)

    with pytest.raises(KBError, match="answered HTTP 500") as raised:
        _user_client(fail).call("search", {}, user="anna", groups=[])
    assert "Sign in" not in str(raised.value)


@pytest.mark.parametrize("status", [401, 403])
def test_012_d_the_service_account_keeps_the_plain_message(
    status: int,
) -> None:
    def refuse(request: urllib.request.Request, _timeout: float) -> bytes:
        if request.full_url.endswith("/token"):
            return json.dumps({"access_token": "t", "expires_in": 60}).encode()
        raise KBHttpError(status)

    with pytest.raises(KBError, match=f"answered HTTP {status}") as raised:
        _client(refuse).call("search", {}, user="anna", groups=[])
    assert "Sign in" not in str(raised.value)


def test_013_an_unreachable_base_is_an_error_without_the_token() -> None:
    def unreachable(_request: urllib.request.Request, _timeout: float) -> bytes:
        raise KBError("The base cannot be reached: connection refused.")

    with pytest.raises(KBError, match="cannot be reached") as raised:
        _user_client(unreachable).call("search", {}, user="anna", groups=[])
    assert TOKEN not in str(raised.value)


def test_014_no_message_holds_the_user_token() -> None:
    def refuse(status: int) -> Opener:
        def opener(_request: urllib.request.Request, _timeout: float) -> bytes:
            raise KBHttpError(status)

        return opener

    def unreachable(_request: urllib.request.Request, _timeout: float) -> bytes:
        raise KBError("The base cannot be reached: down.")

    def not_json(_request: urllib.request.Request, _timeout: float) -> bytes:
        return b"not json"

    messages: List[str] = []
    for opener_ in (refuse(401), refuse(403), refuse(500), unreachable):
        with pytest.raises(KBError) as raised:
            _user_client(opener_).call("search", {}, user="anna", groups=[])
        messages.append(str(raised.value))
    with pytest.raises(KBError) as raised:
        _user_client(not_json).call("search", {}, user="anna", groups=[])
    messages.append(str(raised.value))
    with pytest.raises(KBError) as raised:
        _user_client(Server(), tokens=[None]).call(
            "search", {}, user="anna", groups=[]
        )
    messages.append(str(raised.value))
    assert len(messages) == 6
    assert all(TOKEN not in message_ for message_ in messages)
    # Nor the configuration, as a log would show it.
    assert TOKEN not in repr(_user_client(Server())._config)


def test_015_a_user_token_never_follows_a_redirect() -> None:
    received: List[Optional[str]] = []

    class Target(BaseHTTPRequestHandler):
        # A 302 turns the POST into a GET, with the headers kept.
        def do_GET(self) -> None:  # noqa: N802
            received.append(self.headers.get("Authorization"))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_: Any) -> None:
            pass

    with _serving(Target) as target:

        class Redirect(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                self.send_response(302)
                self.send_header("Location", _loopback_url(target) + "/mcp")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *_: Any) -> None:
                pass

        with _serving(Redirect) as redirecting:
            client = _user_client(None, url=_loopback_url(redirecting))
            with pytest.raises(KBError) as raised:
                client.call("search", {"query": "a"}, user="anna", groups=[])
    assert "HTTP 302" in str(raised.value)
    assert TOKEN not in str(raised.value)
    assert received == []


@pytest.mark.parametrize("proxy_variable", ["http_proxy", "HTTP_PROXY"])
@pytest.mark.parametrize(
    "target_prefix",
    [
        "http://127.0.0.1",
        "HTTP://127.0.0.1",
        "http://localhost",
        "HTTP://localhost",
    ],
)
def test_015_b_a_user_token_in_clear_never_goes_to_a_proxy(
    monkeypatch: pytest.MonkeyPatch, proxy_variable: str, target_prefix: str
) -> None:
    seen_by_proxy: List[str] = []
    seen_by_target: List[Optional[str]] = []

    class Proxy(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            seen_by_proxy.append(self.headers.get("Authorization") or "")
            self.send_response(502)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_: Any) -> None:
            pass

    class Target(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            seen_by_target.append(self.headers.get("Authorization"))
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            body_text = json.dumps(
                {"request_id": "r1", "result": {"text": "found"}}
            )
            answer = json.dumps(
                {"result": {"content": [{"type": "text", "text": body_text}]}}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

        def log_message(self, *_: Any) -> None:
            pass

    with _serving(Proxy) as proxy, _serving(Target) as target:
        for variable_ in (
            "http_proxy",
            "HTTP_PROXY",
            "all_proxy",
            "ALL_PROXY",
            "no_proxy",
            "NO_PROXY",
        ):
            monkeypatch.delenv(variable_, raising=False)
        monkeypatch.setenv(proxy_variable, _loopback_url(proxy))
        monkeypatch.setenv("no_proxy", "")
        monkeypatch.setenv("NO_PROXY", "")
        target_url = f"{target_prefix}:{target.server_address[1]}"
        client = _user_client(None, url=target_url)
        result = client.call("search", {"query": "a"}, user="anna", groups=[])
    assert result.ok
    assert seen_by_proxy == []
    assert seen_by_target == [f"Bearer {TOKEN}"]


def test_016_the_service_account_mode_is_unchanged() -> None:
    server = Server()
    _client(server).call("search", {"query": "a"}, user="anna", groups=[])
    token_requests = [
        request_
        for request_ in server.requests
        if request_.full_url.endswith("/token")
    ]
    assert len(token_requests) == 1
    form = urllib.parse.parse_qs(token_requests[0].data.decode())
    assert form["grant_type"] == ["client_credentials"]
    assert form["client_secret"] == ["s3cret"]
