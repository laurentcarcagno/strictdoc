"""
A small MCP server of the knowledge base for the end2end tests: JSON-RPC over
HTTP, on the loopback address of the computer, so no test reaches a real
service. It keeps every request with its Authorization header, so that a test
can tell whose token came and that nothing else did.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import TracebackType
from typing import Any, Dict, List, Optional, Type

from tests.end2end.desktop.fake_openai import MODEL
from tests.support.kb_fixture import CITATION, REQ_TEXT

MISSION = "isis"
TOOL_NAMES = ("search", "get_requirement")
SECTION = {
    "doc_ref": CITATION["doc_ref"],
    "edition": CITATION["edition"],
    "numero": CITATION["section"],
    "titre": "Heartbeat",
    "extract": REQ_TEXT,
}


class FakeKB:
    def __init__(self) -> None:
        # When it is given, every request gets this HTTP status and no data.
        self.refuse_status: Optional[int] = None
        # One entry for each request: the path, what it asked for and its
        # Authorization header.
        self.requests: List[Dict[str, Any]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                message = json.loads(self.rfile.read(length) or b"{}")
                outer.requests.append(
                    {
                        "path": self.path,
                        "method": message.get("method"),
                        "tool": (message.get("params") or {}).get("name"),
                        "authorization": self.headers.get("Authorization"),
                    }
                )
                if outer.refuse_status is not None:
                    self._send({"error": "refused"}, outer.refuse_status)
                    return
                if self.path != "/mcp":
                    self._send({"error": "not found"}, 404)
                    return
                self._send(outer._answer(message))

            def _send(self, body: Dict[str, Any], status: int = 200) -> None:
                raw = json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_: Any) -> None:
                pass

        self._server = HTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True
        )

    @property
    def url(self) -> str:
        """The address to give as the one of the knowledge base."""
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def _answer(self, message: Dict[str, Any]) -> Dict[str, Any]:
        if message.get("method") == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": message.get("id"),
                "result": {
                    "tools": [
                        {
                            "name": name_,
                            "description": f"The tool {name_}.",
                            "inputSchema": {"type": "object"},
                        }
                        for name_ in TOOL_NAMES
                    ]
                },
            }
        name = (message.get("params") or {}).get("name")
        if name == "list_missions":
            body: Dict[str, Any] = {
                "request_id": "kb-1",
                "result": {
                    "missions": [
                        {
                            "code": MISSION,
                            "classification": "interne",
                            "allowed_models": [MODEL],
                        }
                    ]
                },
            }
        else:
            body = {
                "request_id": "kb-2",
                "result": {"sections": [SECTION]},
                "citations": [CITATION],
            }
        return {
            "jsonrpc": "2.0",
            "id": message.get("id"),
            "result": {
                "content": [{"type": "text", "text": json.dumps(body)}],
                "isError": False,
            },
        }

    def __enter__(self) -> "FakeKB":
        self._thread.start()
        return self

    def __exit__(
        self,
        exception_type: Optional[Type[BaseException]],
        exception: Optional[BaseException],
        traceback: Optional[TracebackType],
    ) -> None:
        self._server.shutdown()
        self._server.server_close()
