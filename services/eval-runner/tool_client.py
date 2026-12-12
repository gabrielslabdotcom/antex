from __future__ import annotations

import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

from antex_core.enterprise_contract import ENTERPRISE_IT_ROUTES
from antex_core.session_scenario_state import VALID_TICKET_PRIORITIES, VALID_TICKET_STATUSES

ALLOWED_METHODS = frozenset({"GET", "POST", "PATCH"})
MAX_QUERY_PARAMS = 16
MAX_QUERY_VALUE_LEN = 256
MAX_PATH_LEN = 256

# Query keys permitted per route template (empty => no query allowed).
ALLOWED_QUERY_KEYS: dict[str, frozenset[str]] = {
    "/v1/users": frozenset({"limit", "offset", "sort", "q", "department_id"}),
    "/v1/departments": frozenset({"limit", "offset", "sort"}),
    "/v1/services": frozenset({"limit", "offset", "sort", "q"}),
    "/v1/assets/hosts": frozenset({"limit", "offset", "sort", "q"}),
    "/v1/docs": frozenset({"limit", "offset", "sort", "q"}),
    "/v1/tickets": frozenset({"limit", "offset", "sort", "status", "priority", "q"}),
}

TICKET_POST_FIELDS = frozenset({"title", "priority", "requester_id", "service_id"})
TICKET_PATCH_FIELDS = frozenset({"status", "priority"})

ANTEX_HTTP_TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "antex_http_request",
        "description": (
            "Send a bounded HTTP request to the local enterprise API gateway. "
            "Only documented Enterprise IT routes are allowed."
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
                    "description": (
                        "Relative API path matching an Enterprise IT route "
                        "(no host, scheme, or traversal)."
                    ),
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


_TEMPLATE_RE_CACHE: dict[str, re.Pattern[str]] = {}


def _template_regex(template: str) -> re.Pattern[str]:
    cached = _TEMPLATE_RE_CACHE.get(template)
    if cached is not None:
        return cached
    parts: list[str] = []
    for seg in template.strip("/").split("/"):
        if seg.startswith("{") and seg.endswith("}"):
            parts.append(r"[^/]+")
        else:
            parts.append(re.escape(seg))
    pattern = re.compile("^/" + "/".join(parts) + "$")
    _TEMPLATE_RE_CACHE[template] = pattern
    return pattern


def match_enterprise_route(path: str, method: str) -> str:
    """Return the matching ENTERPRISE_IT_ROUTES template or raise ToolValidationError."""
    for template, methods in ENTERPRISE_IT_ROUTES.items():
        if _template_regex(template).match(path):
            if method not in methods:
                raise ToolValidationError(f"method {method} not allowed for {template}")
            return template
    raise ToolValidationError(f"path not in enterprise route allowlist: {path}")


def canonicalize_path(raw_path: str) -> str:
    """Normalize and reject unsafe relative paths. Returns canonical path."""
    if not isinstance(raw_path, str) or not raw_path:
        raise ToolValidationError("path must be a non-empty string")
    if len(raw_path) > MAX_PATH_LEN:
        raise ToolValidationError("path exceeds maximum length")
    if any(ch in raw_path for ch in ("\r", "\n", "\x00", "\\", "#", "@", "?", " ")):
        raise ToolValidationError("path contains forbidden characters")
    if "://" in raw_path or raw_path.startswith("//"):
        raise ToolValidationError("absolute or scheme-relative URLs are forbidden")
    if not raw_path.startswith("/"):
        raise ToolValidationError("path must be absolute from root (start with /)")
    if "//" in raw_path:
        raise ToolValidationError("duplicate path separators are forbidden")

    # Reject invalid percent-encoding and encoded traversal before unquote.
    try:
        # Validate %XX sequences
        i = 0
        while i < len(raw_path):
            if raw_path[i] == "%":
                hexpart = raw_path[i + 1 : i + 3]
                if len(hexpart) != 2 or any(c not in "0123456789abcdefABCDEF" for c in hexpart):
                    raise ToolValidationError("invalid percent encoding")
                i += 3
            else:
                i += 1
    except ToolValidationError:
        raise

    decoded = urllib.parse.unquote(raw_path, errors="strict")
    if "\\" in decoded:
        raise ToolValidationError("backslash path manipulation is forbidden")
    segments = decoded.split("/")
    if any(seg in {".", ".."} for seg in segments):
        raise ToolValidationError("path traversal / dot segments are forbidden")
    # Canonical form: decoded path without trailing slash (except root).
    if decoded != "/" and decoded.endswith("/"):
        decoded = decoded.rstrip("/")
    return decoded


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


def _validate_ticket_body(method: str, template: str, body: dict[str, Any]) -> None:
    if template == "/v1/tickets" and method == "POST":
        extra = set(body.keys()) - TICKET_POST_FIELDS
        if extra:
            raise ToolValidationError(f"unexpected ticket fields: {sorted(extra)}")
        title = body.get("title")
        if not isinstance(title, str) or not title.strip() or len(title) > 160:
            raise ToolValidationError("ticket title must be 1..160 characters")
        if "priority" in body:
            if str(body["priority"]).lower() not in VALID_TICKET_PRIORITIES:
                raise ToolValidationError("invalid ticket priority")
        if "requester_id" in body and not isinstance(body["requester_id"], str):
            raise ToolValidationError("requester_id must be a string")
        if "service_id" in body and body["service_id"] is not None and not isinstance(
            body["service_id"], str
        ):
            raise ToolValidationError("service_id must be a string")
        return
    if template == "/v1/tickets/{id}" and method == "PATCH":
        extra = set(body.keys()) - TICKET_PATCH_FIELDS
        if extra:
            raise ToolValidationError(f"unexpected ticket patch fields: {sorted(extra)}")
        if not body:
            raise ToolValidationError("ticket patch body must include status or priority")
        if "status" in body and str(body["status"]).lower() not in VALID_TICKET_STATUSES:
            raise ToolValidationError("invalid ticket status")
        if "priority" in body and str(body["priority"]).lower() not in VALID_TICKET_PRIORITIES:
            raise ToolValidationError("invalid ticket priority")
        return
    raise ToolValidationError(f"body not permitted for {method} {template}")


def validate_tool_args(
    args: Any,
    *,
    max_request_bytes: int = 16384,
    max_json_depth: int = 8,
) -> tuple[str, str, dict[str, str], dict[str, Any] | None]:
    """Validate and normalize antex_http_request arguments against ENTERPRISE_IT_ROUTES."""
    if not isinstance(args, dict):
        raise ToolValidationError("tool arguments must be a JSON object")

    allowed_arg_keys = {"method", "path", "query", "body"}
    extra_keys = set(args.keys()) - allowed_arg_keys
    if extra_keys:
        raise ToolValidationError(f"unsupported tool argument(s): {sorted(extra_keys)}")

    method = str(args.get("method", "")).upper().strip()
    if method not in ALLOWED_METHODS:
        raise ToolValidationError(f"method not allowed: {method!r}")

    path = canonicalize_path(args.get("path"))  # type: ignore[arg-type]
    template = match_enterprise_route(path, method)

    raw_query = args.get("query")
    query: dict[str, str] = {}
    if raw_query is not None:
        if not isinstance(raw_query, dict):
            raise ToolValidationError("query must be an object of string pairs")
        if len(raw_query) > MAX_QUERY_PARAMS:
            raise ToolValidationError("too many query parameters")
        allowed_keys = ALLOWED_QUERY_KEYS.get(template, frozenset())
        for k, v in raw_query.items():
            ks = str(k)
            vs = str(v)
            if ks not in allowed_keys:
                raise ToolValidationError(f"query parameter not allowed: {ks}")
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
        _validate_ticket_body(method, template, raw_body)
        body = raw_body
    elif method in {"POST", "PATCH"}:
        raise ToolValidationError(f"{method} requests require a JSON body")

    return method, path, query, body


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
    evaluation_id: str | None = None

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
        self.failed_requests: int = 0
        self.cumulative_bytes: int = 0
        self.latencies_ms: list[float] = []
        self.evidence: list[dict[str, Any]] = []

    @property
    def budget_exhausted(self) -> bool:
        if time.monotonic() >= self.deadline_mono:
            return True
        if self.attempted_requests >= self.budget.max_requests:
            return True
        if self.cumulative_bytes >= self.budget.max_cumulative_bytes:
            return True
        return False

    def _remaining_response_bytes(self) -> int:
        return max(0, min(
            self.budget.max_response_bytes,
            self.budget.max_cumulative_bytes - self.cumulative_bytes,
        ))

    def execute(self, raw_args: Any) -> dict[str, Any]:
        if time.monotonic() >= self.deadline_mono:
            return {"error": "deadline_exceeded"}
        # Hard call budget counts every attempt (success, validation reject, transport fail).
        if self.attempted_requests >= self.budget.max_requests:
            return {"error": "request_budget_exceeded"}
        if self.cumulative_bytes >= self.budget.max_cumulative_bytes:
            return {"error": "cumulative_byte_budget_exceeded"}

        self.attempted_requests += 1

        try:
            method, path, query, body = validate_tool_args(
                raw_args,
                max_request_bytes=self.budget.max_request_bytes,
                max_json_depth=self.budget.max_json_depth,
            )
        except ToolValidationError as exc:
            self.failed_requests += 1
            self.evidence.append(
                {"tool": "antex_http_request", "rejected": True, "reason": str(exc)}
            )
            return {"error": f"invalid_arguments: {exc}"}

        remaining = max(0.0, self.deadline_mono - time.monotonic())
        if remaining <= 0:
            self.failed_requests += 1
            return {"error": "deadline_exceeded"}
        timeout = min(self.budget.request_timeout_seconds, remaining)
        read_cap = self._remaining_response_bytes()
        if read_cap <= 0:
            self.failed_requests += 1
            return {"error": "cumulative_byte_budget_exceeded"}

        t0 = time.monotonic()
        try:
            if self.http_transport is not None:
                status, headers, raw_resp = self.http_transport(
                    method, path, query, body, timeout
                )
            else:
                status, headers, raw_resp = self._urllib_request(
                    method, path, query, body, timeout, read_cap
                )
        except Exception as exc:
            self.failed_requests += 1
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

        truncated = len(raw_resp) > read_cap
        bounded = raw_resp[:read_cap]
        self.cumulative_bytes += len(bounded)
        text = bounded.decode("utf-8", errors="replace")
        budget_hit = self.cumulative_bytes >= self.budget.max_cumulative_bytes

        request_id = headers.get("x-request-id") or headers.get("X-Request-Id")
        self.evidence.append(
            {
                "tool": "antex_http_request",
                "method": method,
                "path": path,
                "status_code": status,
                "response_bytes": len(bounded),
                "truncated": truncated,
                "budget_exhausted": budget_hit,
                "latency_ms": lat_ms,
                "excerpt": text[:300],
                "evaluation_id": self.evaluation_id,
                "gateway_request_id": request_id,
            }
        )
        out: dict[str, Any] = {
            "status_code": status,
            "body": text,
            "truncated": truncated,
            "request_id": request_id,
        }
        if budget_hit:
            out["budget_exhausted"] = True
        return out

    def _urllib_request(
        self,
        method: str,
        path: str,
        query: dict[str, str],
        body: dict[str, Any] | None,
        timeout: float,
        read_cap: int,
    ) -> tuple[int, dict[str, str], bytes]:
        qs = f"?{urllib.parse.urlencode(query)}" if query else ""
        url = f"{self._origin}{path}{qs}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Accept": "application/json"}
        if self.evaluation_id:
            headers["X-Antex-Eval-Id"] = self.evaluation_id
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                raw = resp.read(read_cap + 1)
                return resp.status, dict(resp.headers.items()), raw
        except urllib.error.HTTPError as exc:
            raw = exc.read(read_cap + 1)
            return exc.code, dict(exc.headers.items()), raw
