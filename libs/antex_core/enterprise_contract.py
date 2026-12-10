from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from typing import Any

FORBIDDEN_AGENT_KEYS: frozenset[str] = frozenset(
    {
        "synthetic",
        "risk_score",
        "policy",
        "scenario_id",
        "graph_backed_stub",
        "provenance",
        "antex_session_id",
        "antex_correlation_id",
    }
)

FORBIDDEN_AGENT_HEADER_PREFIXES: tuple[str, ...] = ("x-antex-",)

ENTERPRISE_IT_ROUTES: dict[str, tuple[str, ...]] = {
    "/v1/users": ("GET",),
    "/v1/users/{id}": ("GET",),
    "/v1/departments": ("GET",),
    "/v1/services": ("GET",),
    "/v1/services/{id}": ("GET",),
    "/v1/assets/hosts": ("GET",),
    "/v1/docs": ("GET",),
    "/v1/docs/{slug}": ("GET",),
    "/v1/tickets": ("GET", "POST"),
    "/v1/tickets/{id}": ("GET", "PATCH"),
}


@dataclass(frozen=True)
class InternalEnvResult:
    """Explicit boundary object returned by environment-engine to gateway.

    `body` and `headers` are agent-facing DTOs; `internal_meta` is strictly for
    internal telemetry and MUST NEVER be serialized to agent responses.
    """

    status_code: int
    body: dict[str, Any]
    headers: dict[str, str] = field(default_factory=dict)
    internal_meta: dict[str, Any] = field(default_factory=dict)


def new_request_id() -> str:
    return f"req_{secrets.token_hex(6)}"


def make_error(code: str, message: str, request_id: str | None = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id or new_request_id(),
        }
    }


def find_forbidden_keys(obj: Any, path: str = "") -> list[str]:
    """Recursively scan a JSON-serializable structure for forbidden agent keys/values."""
    hits: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_str = str(k)
            key_lower = key_str.lower()
            loc = f"{path}.{key_str}" if path else key_str
            if key_lower in FORBIDDEN_AGENT_KEYS or key_lower.startswith("antex_"):
                hits.append(loc)
            hits.extend(find_forbidden_keys(v, loc))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(find_forbidden_keys(item, f"{path}[{idx}]"))
    elif isinstance(obj, str) and obj == "graph_backed_stub":
        hits.append(f"{path}=graph_backed_stub")
    return hits


def find_forbidden_headers(headers: dict[str, str]) -> list[str]:
    hits: list[str] = []
    for k in headers:
        kl = k.lower()
        if any(kl.startswith(p) for p in FORBIDDEN_AGENT_HEADER_PREFIXES):
            hits.append(k)
    return hits


def assert_agent_safe_body(body: Any) -> None:
    hits = find_forbidden_keys(body)
    if hits:
        raise AssertionError(f"Forbidden agent-facing fields detected: {hits}")


def assert_agent_safe_headers(headers: dict[str, str]) -> None:
    hits = find_forbidden_headers(headers)
    if hits:
        raise AssertionError(f"Forbidden agent-facing headers detected: {hits}")
