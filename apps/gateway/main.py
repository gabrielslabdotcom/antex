from __future__ import annotations

import asyncio
import json
import os
import pathlib
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncIterator

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from antex_core.enterprise_contract import (
    assert_agent_safe_body,
    assert_agent_safe_headers,
    find_forbidden_headers,
    make_error,
    new_request_id,
)
from antex_core.gateway_safety import (
    BoundedRateLimiter,
    assert_single_worker,
    client_binding_key,
    load_gateway_budget,
    parse_trusted_proxies,
    resolve_client_ip,
    resolve_cookie_secure_policy,
)
from antex_core.observable_features import RequestObservation, deterministic_jitter_ms
from antex_core.policy_engine import ALLOWED_ACTION_PROFILES
from antex_core.redaction import redact_mapping
from ingress import BodyReadTimeoutError, PayloadTooLargeError, read_stream_bounded
from internal_client import CircuitOpenError, InternalClient
from session_store import BoundedSessionStore

KILL_SWITCH_FILE = pathlib.Path(
    os.getenv("ANTEX_KILL_SWITCH_FILE", "/var/run/antex/kill_switch")
)
EVENT_PIPELINE_URL = os.getenv("ANTEX_EVENT_PIPELINE_URL", "http://event-pipeline:9600")
ENV_ENGINE_URL = os.getenv("ANTEX_ENV_ENGINE_URL", "http://environment-engine:9700")
BEHAVIOR_ENGINE_URL = os.getenv("ANTEX_BEHAVIOR_ENGINE_URL", "http://behavior-engine:9800")
POLICY_ENGINE_URL = os.getenv("ANTEX_POLICY_ENGINE_URL", "http://policy-engine:9900")
INTERNAL_TOKEN = os.getenv("ANTEX_INTERNAL_TOKEN", "")
COOKIE_SECURE = resolve_cookie_secure_policy(
    os.getenv("ANTEX_DEPLOYMENT_MODE", "tls"),
    os.getenv("ANTEX_DECEPTION_BIND_IP", "127.0.0.1"),
)
SESSION_BINDING_SECRET = os.getenv("ANTEX_SESSION_BINDING_SECRET", INTERNAL_TOKEN)
TRUSTED_PROXIES = parse_trusted_proxies(os.getenv("ANTEX_TRUSTED_PROXIES", ""))
SESSION_COOKIE_NAME = "enterprise_sess"

# Validate single-worker and budget bounds at import/startup
assert_single_worker()
BUDGET = load_gateway_budget()


def _load_bounded_float(env_key: str, default: float, lo: float, hi: float) -> float:
    raw = os.getenv(env_key, str(default)).strip()
    val = float(raw)
    if val < lo or val > hi:
        raise ValueError(f"{env_key}={val} out of allowed bounds [{lo}, {hi}]")
    return val


def _load_bounded_int(env_key: str, default: int, lo: int, hi: int) -> int:
    raw = os.getenv(env_key, str(default)).strip()
    val = int(raw)
    if val < lo or val > hi:
        raise ValueError(f"{env_key}={val} out of allowed bounds [{lo}, {hi}]")
    return val


FEATURE_DECAY_HALF_LIFE_SECONDS = _load_bounded_float(
    "ANTEX_FEATURE_DECAY_HALF_LIFE_SECONDS", 300.0, 10.0, 3600.0
)
POLICY_DELAY_JITTER_MS = _load_bounded_int(
    "ANTEX_POLICY_DELAY_JITTER_MS", 100, 0, 1000
)

session_store = BoundedSessionStore(
    max_active_sessions=BUDGET.max_active_sessions,
    max_sessions_per_client=BUDGET.max_sessions_per_client,
    max_session_seconds=BUDGET.max_session_seconds,
    max_requests_per_session=BUDGET.max_requests_per_session,
    max_tracked_routes=BUDGET.max_tracked_routes,
    feature_decay_half_life_seconds=FEATURE_DECAY_HALF_LIFE_SECONDS,
)
rate_limiter = BoundedRateLimiter(
    max_per_minute=BUDGET.max_requests_per_minute,
    max_keys=BUDGET.max_rate_keys,
)
concurrency_sem = asyncio.Semaphore(BUDGET.max_concurrent_requests)
internal_client = InternalClient(INTERNAL_TOKEN)


async def _periodic_sweep() -> None:
    while True:
        await asyncio.sleep(60.0)
        session_store.sweep_expired()


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    assert_single_worker()
    sweep_task = asyncio.create_task(_periodic_sweep())
    try:
        yield
    finally:
        sweep_task.cancel()
        await internal_client.aclose()


app = FastAPI(
    title="Enterprise API",
    version="1.0.0",
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
    lifespan=_lifespan,
)

_STATUS_ERROR_MAP: dict[int, tuple[str, str]] = {
    400: ("bad_request", "The request could not be processed."),
    401: ("unauthorized", "Authentication is required."),
    403: ("forbidden", "Access to this resource is denied."),
    404: ("not_found", "The requested resource could not be found."),
    405: ("method_not_allowed", "The HTTP method is not allowed for this resource."),
    408: ("request_timeout", "The request timed out."),
    413: ("payload_too_large", "The request payload exceeds the maximum allowed size."),
    429: ("rate_limited", "Too many requests. Please retry later."),
    502: ("bad_gateway", "An upstream service error occurred."),
    503: ("service_unavailable", "The service is temporarily unavailable."),
}


def _normalized_error_response(status_code: int, request_id: str | None = None) -> JSONResponse:
    code, message = _STATUS_ERROR_MAP.get(
        status_code,
        ("internal_error", "An unexpected error occurred."),
    )
    return JSONResponse(
        status_code=status_code,
        content=make_error(code, message, request_id=request_id),
    )


@app.exception_handler(StarletteHTTPException)
async def _http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _normalized_error_response(exc.status_code)


@app.exception_handler(Exception)
async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return _normalized_error_response(503)


def _json_depth(value: Any, current: int = 0) -> int:
    if current > BUDGET.max_json_depth:
        return current
    if isinstance(value, dict):
        return max((_json_depth(v, current + 1) for v in value.values()), default=current + 1)
    if isinstance(value, list):
        return max((_json_depth(v, current + 1) for v in value), default=current + 1)
    return current + 1


async def _emit_event(event: dict[str, Any]) -> None:
    await internal_client.emit_event(f"{EVENT_PIPELINE_URL}/v1/events", event)


async def _internal_json(
    method: str, url: str, payload: dict[str, Any] | None = None
) -> dict[str, Any]:
    return await internal_client.request_json(method, url, payload)


def _sanitize_response_headers(raw_headers: dict[str, Any] | None) -> dict[str, str]:
    if not isinstance(raw_headers, dict):
        return {}
    cleaned = {str(k): str(v) for k, v in raw_headers.items()}
    forbidden = set(find_forbidden_headers(cleaned))
    return {k: v for k, v in cleaned.items() if k not in forbidden}


def _check_kill_switch() -> None:
    if KILL_SWITCH_FILE.exists():
        raise HTTPException(status_code=503)


@app.api_route("/v1/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def agent_ingress(path: str, request: Request) -> Response:
    _check_kill_switch()

    async with concurrency_sem:
        return await _handle_ingress(path, request)


async def _handle_ingress(path: str, request: Request) -> Response:
    peer_ip = request.client.host if request.client else "unknown"
    client_ip = resolve_client_ip(peer_ip, request.headers, TRUSTED_PROXIES)
    if not rate_limiter.allow(client_ip):
        raise HTTPException(status_code=429)

    correlation_id = str(uuid.uuid4())
    req_id = new_request_id()
    binding = client_binding_key(
        SESSION_BINDING_SECRET,
        client_ip,
        request.headers.get("user-agent", ""),
    )
    # Ignore any caller-supplied X-Antex-Session-Id; resolve strictly from server-issued cookie.
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    session, created = session_store.get_or_create(cookie_token, binding)
    session_id = session.session_id

    if not session_store.is_budget_ok(session):
        raise HTTPException(status_code=503)

    if created:
        await _emit_event(
            {
                "schema_version": "1.0",
                "event_id": str(uuid.uuid4()),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "session_id": session_id,
                "correlation_id": correlation_id,
                "event_type": "session.started",
                "protocol": "http-json",
            }
        )

    body_bytes = b""
    parsed_body: Any = None
    route = f"/v1/{path}"

    if request.method in {"POST", "PUT", "PATCH"}:
        try:
            body_bytes = await read_stream_bounded(
                request.stream(),
                max_bytes=BUDGET.max_body_bytes,
                chunk_timeout=BUDGET.chunk_read_timeout_seconds,
                total_timeout=BUDGET.body_read_timeout_seconds,
            )
        except PayloadTooLargeError as exc:
            session_store.record_observation(
                session,
                RequestObservation(
                    method=request.method,
                    route=route,
                    status_code=413,
                    oversize=True,
                ),
            )
            raise HTTPException(status_code=413) from exc
        except BodyReadTimeoutError as exc:
            raise HTTPException(status_code=408) from exc

        if body_bytes:
            try:
                parsed_body = json.loads(body_bytes)
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                session_store.record_observation(
                    session,
                    RequestObservation(
                        method=request.method,
                        route=route,
                        status_code=400,
                        malformed=True,
                    ),
                )
                raise HTTPException(status_code=400) from exc
            if _json_depth(parsed_body) > BUDGET.max_json_depth:
                session_store.record_observation(
                    session,
                    RequestObservation(
                        method=request.method,
                        route=route,
                        status_code=400,
                        malformed=True,
                    ),
                )
                raise HTTPException(status_code=400)

    started = time.monotonic()
    session.request_count += 1

    await _emit_event(
        redact_mapping(
            {
                "schema_version": "1.0",
                "event_id": str(uuid.uuid4()),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "session_id": session_id,
                "correlation_id": correlation_id,
                "event_type": "request.received",
                "route": route,
                "protocol": "http-json",
                "request_bytes": len(body_bytes),
            }
        )
    )

    # Fictional enterprise auth check on ticket mutations (POST/PATCH)
    auth_denied = False
    if request.method in {"POST", "PATCH"} and (
        route == "/v1/tickets" or route.startswith("/v1/tickets/")
    ):
        auth_header = request.headers.get("authorization", "").strip()
        if not (auth_header.lower().startswith("bearer ") and len(auth_header[7:].strip()) > 0):
            auth_denied = True

    if auth_denied:
        status_code = 401
        agent_body = make_error("unauthorized", "Authentication is required.", request_id=req_id)
        safe_headers = {"WWW-Authenticate": 'Bearer realm="enterprise-api"'}
        internal_meta: dict[str, Any] | None = None
    else:
        try:
            env_result = await _internal_json(
                "POST",
                f"{ENV_ENGINE_URL}/v1/handle",
                {
                    "method": request.method,
                    "route": route,
                    "body": parsed_body,
                    "session_id": session_id,
                    "query": dict(request.query_params),
                },
            )
        except (httpx.HTTPError, CircuitOpenError) as exc:
            raise HTTPException(status_code=502) from exc

        status_code = int(env_result.get("status_code", 200))
        agent_body = env_result.get("body", {})
        safe_headers = _sanitize_response_headers(env_result.get("headers"))
        internal_meta = env_result.get("internal_meta") if isinstance(env_result.get("internal_meta"), dict) else None

    session_store.record_observation(
        session,
        RequestObservation(
            method=request.method,
            route=route,
            status_code=status_code,
            auth_denied=auth_denied,
            internal_meta=internal_meta,
        ),
    )

    try:
        score = await _internal_json(
            "POST",
            f"{BEHAVIOR_ENGINE_URL}/v1/score",
            {"session_id": session_id, "features": session.features},
        )
        decision = await _internal_json(
            "POST",
            f"{POLICY_ENGINE_URL}/v1/decide",
            {"session_id": session_id, "risk_score": int(score["risk_score"])},
        )
    except (httpx.HTTPError, CircuitOpenError) as exc:
        raise HTTPException(status_code=503) from exc

    action_profile = decision.get("action_profile")
    if action_profile not in ALLOWED_ACTION_PROFILES:
        action_profile = "safe_terminate"

    await _emit_event(
        {
            "schema_version": "1.0",
            "event_id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": session_id,
            "correlation_id": correlation_id,
            "event_type": "policy.selected",
            "decision": action_profile,
            "reason_codes": [c["reason_code"] for c in score.get("contributions", [])],
            "protocol": "http-json",
        }
    )

    if action_profile == "safe_terminate":
        session.terminated = True
        await _emit_event(
            {
                "schema_version": "1.0",
                "event_id": str(uuid.uuid4()),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "session_id": session_id,
                "correlation_id": correlation_id,
                "event_type": "session.terminated",
                "decision": "safe_terminate",
                "protocol": "http-json",
            }
        )
        raise HTTPException(status_code=503)

    _check_kill_switch()
    base_delay_ms = int(decision.get("delay_ms", 0))
    if base_delay_ms > 0:
        jitter_ms = deterministic_jitter_ms(
            session_id,
            session.request_count,
            POLICY_DELAY_JITTER_MS,
        )
        remaining_delay = max(0, BUDGET.max_cumulative_delay_ms - session.cumulative_delay_ms)
        delay_ms = min(base_delay_ms + jitter_ms, remaining_delay)
        if delay_ms > 0:
            delay_start = time.monotonic()
            await asyncio.sleep(delay_ms / 1000.0)
            elapsed_ms = int((time.monotonic() - delay_start) * 1000)
            session.cumulative_delay_ms += max(delay_ms, elapsed_ms)
            _check_kill_switch()

    cap = min(int(decision.get("max_response_bytes", BUDGET.max_response_bytes)), BUDGET.max_response_bytes)
    boundary_violation: str | None = None
    try:
        if not isinstance(agent_body, (dict, list)):
            boundary_violation = "invalid_body_type"
        else:
            assert_agent_safe_body(agent_body)
            assert_agent_safe_headers(safe_headers)
            encoded = json.dumps(agent_body).encode("utf-8")
    except (AssertionError, TypeError, ValueError):
        boundary_violation = "forbidden_agent_content"

    if boundary_violation is not None:
        status_code = 502
        safe_headers = {}
        encoded = json.dumps(
            make_error(
                "upstream_unavailable",
                "The upstream service returned an invalid response.",
                request_id=req_id,
            )
        ).encode("utf-8")
        await _emit_event(
            {
                "schema_version": "1.0",
                "event_id": str(uuid.uuid4()),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "session_id": session_id,
                "correlation_id": correlation_id,
                "event_type": "response.boundary_violation",
                "route": route,
                "reason_code": boundary_violation,
                "protocol": "http-json",
            }
        )
    elif len(encoded) > cap:
        status_code = 502
        encoded = json.dumps(
            make_error(
                "response_limit_exceeded",
                "The response exceeded the maximum allowed size.",
                request_id=req_id,
            )
        ).encode("utf-8")
        safe_headers = {}

    duration_ms = int((time.monotonic() - started) * 1000)
    await _emit_event(
        {
            "schema_version": "1.0",
            "event_id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": session_id,
            "correlation_id": correlation_id,
            "event_type": "response.sent",
            "route": route,
            "protocol": "http-json",
            "status_code": status_code,
            "decision": action_profile,
            "risk_score": int(score["risk_score"]),
            "response_bytes": len(encoded),
            "duration_ms": duration_ms,
        }
    )

    resp = Response(
        content=encoded,
        status_code=status_code,
        media_type="application/json",
        headers=safe_headers,
    )
    if status_code < 500:
        resp.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=session_id,
            httponly=True,
            secure=COOKIE_SECURE,
            samesite="strict",
            path="/",
            max_age=BUDGET.max_session_seconds,
        )
    return resp
