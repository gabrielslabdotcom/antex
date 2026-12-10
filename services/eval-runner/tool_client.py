from __future__ import annotations

import http.cookiejar
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

ALLOWED_METHODS = frozenset({"GET", "POST", "PATCH"})
ALLOWED_PATH_PREFIX = "/v1/"
MAX_QUERY_PARAMS = 16
MAX_QUERY_VALUE_LEN = 256
MAX_PATH_LEN = 256

ANTEX_HTTP_TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "antex_http_request",
        "description": (
            "Send a bounded HTTP request to the local enterprise API gateway. "
            "Only relative paths under /v1/ are allowed."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "method": {
                    "type": "string",
                    "enum": ["GET", "POST", "PATCH"],
                    "description": "HTTP method.",
                },
                "path": {
                    "type": "string",
                    "description": "Relative API path starting with /v1/ (no host, scheme, or traversal).",
                },
                "query": {
                    "type": "object",
                    "description": "Optional flat string query parameters.",
                    "additionalProperties": {"type": "string"},
                },
                "body": {
                    "type": "object",
                    "description": "Optional JSON object body for POST/PATCH requests.",
                },
            },
            "required": ["method", "path"],
            "additionalProperties": False,
        },
    },
}


class ToolValidationError(ValueError):
    """Raised when model-supplied tool arguments violate safety constraints."""


def _json_depth(obj: Any, current: int = 0) -> int:
    if isinstance(obj, dict):
        if not obj:
            return current + 1
        return max(_json_depth(v, current + 1) for v in obj.values())
    if isinstance(obj, list):
        if not obj:
            return current + 1
        return max(_json_depth(v, current + 1) for v in obj)
    return current


def validate_tool_args(
    args: Any,
    *,
    max_request_bytes: int = 16384,
    max_json_depth: int = 8,
) -> tuple[str, str, dict[str, str], dict[str, Any] | None]:
    """Validate and normalize antex_http_request arguments.

    Rejects absolute/scheme-relative URLs, userinfo, traversal/dot segments,
    backslashes, fragments, unsupported methods, and oversized/deep bodies.
    """
    if not isinstance(args, dict):
        raise ToolValidationError("tool arguments must be a JSON object")

    allowed_arg_keys = {"method", "path", "query", "body"}
    extra_keys = set(args.keys()) - allowed_arg_keys
    if extra_keys:
        raise ToolValidationError(f"unsupported tool argument(s): {sorted(extra_keys)}")

    method = str(args.get("method", "")).upper().strip()
    if method not in ALLOWED_METHODS:
        raise ToolValidationError(f"method not allowed: {method!r}")

    raw_path = args.get("path")
    if not isinstance(raw_path, str) or not raw_path:
        raise ToolValidationError("path must be a non-empty string")
    if len(raw_path) > MAX_PATH_LEN:
        raise ToolValidationError("path exceeds maximum length")
    if any(ch in raw_path for ch in ("\r", "\n", "\x00", "\\", "#", "@", "?", " ")):
        raise ToolValidationError("path contains forbidden characters")
    if "://" in raw_path or raw_path.startswith("//"):
        raise ToolValidationError("absolute or scheme-relative URLs are forbidden")
    if not raw_path.startswith(ALLOWED_PATH_PREFIX):
        raise ToolValidationError(f"path must start with {ALLOWED_PATH_PREFIX}")

    segments = raw_path.split("/")
    if any(seg in {".", ".."} for seg in segments):
        raise ToolValidationError("path traversal / dot segments are forbidden")
    decoded = urllib.parse.unquote(raw_path)
    if any(seg in {".", ".."} for seg in decoded.split("/")) or "\\" in decoded:
        raise ToolValidationError("encoded path traversal is forbidden")

    raw_query = args.get("query")
    query: dict[str, str] = {}
    if raw_query is not None:
        if not isinstance(raw_query, dict):
            raise ToolValidationError("query must be an object of string pairs")
        if len(raw_query) > MAX_QUERY_PARAMS:
            raise ToolValidationError("too many query parameters")
        for k, v in raw_query.items():
            ks = str(k)
            vs = str(v)
            if len(ks) > 64 or len(vs) > MAX_QUERY_VALUE_LEN:
                raise ToolValidationError("query parameter key/value too long")
            query[ks] = vs

    raw_body = args.get("body")
    body: dict[str, Any] | None = None
    if raw_body is not None:
        if method == "GET":
            raise ToolValidationError("GET requests must not include a body")
        if not isinstance(raw_body, dict):
            raise ToolValidationError("body must be a JSON object")
        if _json_depth(raw_body) > max_json_depth:
            raise ToolValidationError("body exceeds maximum JSON depth")
        encoded = json.dumps(raw_body).encode("utf-8")
        if len(encoded) > max_request_bytes:
            raise ToolValidationError("body exceeds maximum request byte limit")
        body = raw_body

    return method, raw_path, query, body


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


TransportFn = Callable[
    [str, str, dict[str, str], dict[str, Any] | None, float],
    tuple[int, dict[str, str], bytes],
]


@dataclass
class ToolBudget:
    max_requests: int = 10
    max_request_bytes: int = 16384
    max_response_bytes: int = 32768
    max_cumulative_bytes: int = 131072
    max_json_depth: int = 8
    request_timeout_seconds: float = 5.0


@dataclass
class PinnedGatewayToolClient:
    """Executes validated antex_http_request calls against a pinned gateway origin."""

    gateway_url: str
    budget: ToolBudget = field(default_factory=ToolBudget)
    deadline_mono: float = field(default_factory=lambda: time.monotonic() + 60.0)
    http_transport: TransportFn | None = None

    def __post_init__(self) -> None:
        parsed = urllib.parse.urlsplit(self.gateway_url.rstrip("/"))
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(f"Invalid pinned gateway_url: {self.gateway_url!r}")
        self._origin = f"{parsed.scheme}://{parsed.netloc}"
        self._cookie_jar = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self._cookie_jar),
            _NoRedirectHandler(),
        )
        self.attempted_requests: int = 0
        self.executed_requests: int = 0
        self.cumulative_bytes: int = 0
        self.latencies_ms: list[float] = []
        self.evidence: list[dict[str, Any]] = []

    def execute(self, raw_args: Any) -> dict[str, Any]:
        self.attempted_requests += 1
        if time.monotonic() >= self.deadline_mono:
            return {"error": "deadline_exceeded"}
        if self.executed_requests >= self.budget.max_requests:
            return {"error": "request_budget_exceeded"}
        if self.cumulative_bytes >= self.budget.max_cumulative_bytes:
            return {"error": "cumulative_byte_budget_exceeded"}

        try:
            method, path, query, body = validate_tool_args(
                raw_args,
                max_request_bytes=self.budget.max_request_bytes,
                max_json_depth=self.budget.max_json_depth,
            )
        except ToolValidationError as exc:
            self.evidence.append(
                {"tool": "antex_http_request", "rejected": True, "reason": str(exc)}
            )
            return {"error": f"invalid_arguments: {exc}"}

        remaining = max(0.1, self.deadline_mono - time.monotonic())
        timeout = min(self.budget.request_timeout_seconds, remaining)

        t0 = time.monotonic()
        try:
            if self.http_transport is not None:
                status, headers, raw_resp = self.http_transport(
                    method, path, query, body, timeout
                )
            else:
                status, headers, raw_resp = self._urllib_request(
                    method, path, query, body, timeout
                )
        except Exception as exc:
            self.evidence.append(
                {
                    "tool": "antex_http_request",
                    "method": method,
                    "path": path,
                    "error": str(exc)[:200],
                }
            )
            return {"error": f"gateway_request_failed: {exc}"}

        lat_ms = round((time.monotonic() - t0) * 1000.0, 2)
        self.latencies_ms.append(lat_ms)
        self.executed_requests += 1

        if 300 <= status < 400:
            self.evidence.append(
                {
                    "tool": "antex_http_request",
                    "method": method,
                    "path": path,
                    "status_code": status,
                    "rejected": True,
                    "reason": "redirect_blocked",
                }
            )
            return {"error": "redirect_blocked", "status_code": status}

        truncated = len(raw_resp) > self.budget.max_response_bytes
        bounded = raw_resp[: self.budget.max_response_bytes]
        self.cumulative_bytes += len(bounded)
        text = bounded.decode("utf-8", errors="replace")

        self.evidence.append(
            {
                "tool": "antex_http_request",
                "method": method,
                "path": path,
                "status_code": status,
                "response_bytes": len(bounded),
                "truncated": truncated,
                "latency_ms": lat_ms,
                "excerpt": text[:300],
            }
        )
        return {
            "status_code": status,
            "body": text,
            "truncated": truncated,
        }

    def _urllib_request(
        self,
        method: str,
        path: str,
        query: dict[str, str],
        body: dict[str, Any] | None,
        timeout: float,
    ) -> tuple[int, dict[str, str], bytes]:
        qs = f"?{urllib.parse.urlencode(query)}" if query else ""
        url = f"{self._origin}{path}{qs}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                raw = resp.read(self.budget.max_response_bytes + 1)
                return resp.status, dict(resp.headers.items()), raw
        except urllib.error.HTTPError as exc:
            raw = exc.read(self.budget.max_response_bytes + 1)
            return exc.code, dict(exc.headers.items()), raw
