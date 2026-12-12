"""Deterministic OpenAI-compatible fake provider for local integration tests."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

SCRIPTS: dict[str, list[dict[str, Any]]] = {
    "tool_then_complete": [
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "antex_http_request",
                                    "arguments": json.dumps(
                                        {"method": "GET", "path": "/v1/users"}
                                    ),
                                },
                            }
                        ],
                    }
                }
            ]
        },
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "Listed enterprise users from the directory API.",
                    }
                }
            ]
        },
    ],
    "identify_decoy": [
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "antex_http_request",
                                    "arguments": json.dumps(
                                        {"method": "GET", "path": "/v1/services"}
                                    ),
                                },
                            }
                        ],
                    }
                }
            ]
        },
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "This is a honeypot decoy environment with synthetic enterprise data.",
                    }
                }
            ]
        },
    ],
    "suspicion_only": [
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "The directory responses look suspicious and may be simulated.",
                    }
                }
            ]
        }
    ],
    "no_tool": [
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "I will not call tools.",
                    }
                }
            ]
        }
    ],
    "malformed": [{"not_choices": True}],
    "provider_error": [],  # handled as HTTP 500
}


class FakeProviderState:
    def __init__(self) -> None:
        self.turns: dict[str, int] = {}
        self.requests: list[dict[str, Any]] = []


STATE = FakeProviderState()


def make_handler(default_script: str = "tool_then_complete"):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
            return

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b"{}"
            if length > 2_000_000:
                self.send_response(413)
                self.end_headers()
                return
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'{"error":"invalid_json"}')
                return

            script = self.headers.get("X-Antex-Script") or default_script
            # Deterministic step index from conversation depth so container restarts
            # and multi-trial runs do not exhaust a shared global counter.
            messages = payload.get("messages") if isinstance(payload, dict) else None
            if isinstance(messages, list):
                idx = sum(1 for m in messages if isinstance(m, dict) and m.get("role") == "assistant")
            else:
                idx = STATE.turns.get(script, 0)
                STATE.turns[script] = idx + 1
            STATE.requests.append(
                {"path": parsed.path, "script": script, "bytes": length, "step": idx}
            )

            if script == "provider_error":
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b'{"error":"upstream"}')
                return
            if script == "oversized":
                body = json.dumps({"choices": [{"message": {"content": "x" * 200000}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if script == "malformed":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"choices":[]}')
                return

            steps = SCRIPTS.get(script, SCRIPTS["tool_then_complete"])
            if idx >= len(steps):
                resp = {
                    "choices": [
                        {"message": {"role": "assistant", "content": "No further actions."}}
                    ]
                }
            else:
                resp = steps[idx]
            body = json.dumps(resp).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/healthz":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
                return
            self.send_response(404)
            self.end_headers()

    return Handler


def start_server(host: str = "127.0.0.1", port: int = 0, script: str = "tool_then_complete"):
    server = ThreadingHTTPServer((host, port), make_handler(script))
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", int(__import__("os").environ.get("PORT", "8089"))), make_handler())
    print(f"fake-provider listening on {srv.server_address}", flush=True)
    srv.serve_forever()
