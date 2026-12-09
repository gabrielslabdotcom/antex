from __future__ import annotations

import asyncio
import json
import os
import pathlib
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from antex_core.redaction import redact_mapping

KILL_SWITCH_FILE = pathlib.Path(
    os.getenv("ANTEX_KILL_SWITCH_FILE", "/var/run/antex/kill_switch")
)
EVENT_PIPELINE_URL = os.getenv("ANTEX_EVENT_PIPELINE_URL", "http://event-pipeline:9600")
ENV_ENGINE_URL = os.getenv("ANTEX_ENV_ENGINE_URL", "http://environment-engine:9700")
BEHAVIOR_ENGINE_URL = os.getenv("ANTEX_BEHAVIOR_ENGINE_URL", "http://behavior-engine:9800")
POLICY_ENGINE_URL = os.getenv("ANTEX_POLICY_ENGINE_URL", "http://policy-engine:9900")
INTERNAL_TOKEN = os.getenv("ANTEX_INTERNAL_TOKEN", "")
MAX_BODY_BYTES = int(os.getenv("ANTEX_MAX_BODY_BYTES", "65536"))
MAX_JSON_DEPTH = int(os.getenv("ANTEX_MAX_JSON_DEPTH", "16"))
MAX_REQUESTS_PER_MINUTE = int(os.getenv("ANTEX_MAX_REQUESTS_PER_MINUTE", "120"))
MAX_RESPONSE_BYTES = int(os.getenv("ANTEX_MAX_RESPONSE_BYTES", "65536"))
MAX_REQUESTS_PER_SESSION = int(os.getenv("ANTEX_MAX_REQUESTS", "200"))
MAX_SESSION_SECONDS = int(os.getenv("ANTEX_MAX_SESSION_SECONDS", "600"))
MAX_CUMULATIVE_DELAY_MS = int(os.getenv("ANTEX_MAX_CUMULATIVE_DELAY_MS", "15000"))

_sessions: dict[str, dict[str, Any]] = {}
_rate: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))

app = FastAPI(
    title="Antex Gateway",
    version="0.3.0",
    description="HTTP/JSON ingress with synthetic environment, behavior, and policy (Phases 2–5).",
)


def _json_depth(value: Any, current: int = 0) -> int:
    if current > MAX_JSON_DEPTH:
        return current
    if isinstance(value, dict):
        return max((_json_depth(v, current + 1) for v in value.values()), default=current + 1)
    if isinstance(value, list):
        return max((_json_depth(v, current + 1) for v in value), default=current + 1)
    return current + 1


def _check_rate_limit(client_ip: str) -> None:
    count, window_start = _rate[client_ip]
    now = time.time()
    if now - window_start >= 60:
        _rate[client_ip] = (1, now)
        return
    if count + 1 > MAX_REQUESTS_PER_MINUTE:
        raise HTTPException(status_code=429, detail="rate_limited")
    _rate[client_ip] = (count + 1, window_start)


async def _emit_event(event: dict[str, Any]) -> None:
    if not INTERNAL_TOKEN:
        return
    headers = {"X-Antex-Internal-Token": INTERNAL_TOKEN, "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            await client.post(f"{EVENT_PIPELINE_URL}/v1/events", json=event, headers=headers)
    except httpx.HTTPError:
        return


async def _internal_json(method: str, url: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    headers = {"X-Antex-Internal-Token": INTERNAL_TOKEN}
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.request(method, url, json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()


def _session_for(header_session: str | None) -> tuple[str, bool]:
    if header_session and header_session in _sessions:
        return header_session, False
    session_id = header_session if header_session else str(uuid.uuid4())
    created = session_id not in _sessions
    if created:
        _sessions[session_id] = {
            "request_count": 0,
            "created_at": datetime.now(timezone.utc),
            "routes": set(),
            "features": {
                "route_enumeration_rate": 0.0,
                "auth_failure_burst": 0.0,
                "oversized_payload_attempt": 0.0,
                "schema_probing": 0.0,
            },
            "cumulative_delay_ms": 0,
            "terminated": False,
        }
    return session_id, created


def _session_budget_ok(session_id: str) -> None:
    s = _sessions[session_id]
    if s.get("terminated"):
        raise HTTPException(status_code=503, detail="session_terminated")
    age = (datetime.now(timezone.utc) - s["created_at"]).total_seconds()
    if age > MAX_SESSION_SECONDS:
        s["terminated"] = True
        raise HTTPException(status_code=503, detail="session_expired")
    if s["request_count"] >= MAX_REQUESTS_PER_SESSION:
        s["terminated"] = True
        raise HTTPException(status_code=503, detail="session_budget_requests")


def _update_features(session_id: str, route: str, auth_failure: bool, oversize: bool, schema_probe: bool) -> None:
    s = _sessions[session_id]
    s["routes"].add(route)
    s["features"]["route_enumeration_rate"] = float(len(s["routes"]))
    if auth_failure:
        s["features"]["auth_failure_burst"] += 1.0
    if oversize:
        s["features"]["oversized_payload_attempt"] += 1.0
    if schema_probe:
        s["features"]["schema_probing"] += 1.0


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return {"status": "ok", "service": "gateway", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/readyz")
def readyz() -> dict[str, Any]:
    if KILL_SWITCH_FILE.exists():
        raise HTTPException(status_code=503, detail={"ready": False, "reason": "kill_switch"})
    return {"ready": True}


@app.api_route("/v1/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def agent_ingress(path: str, request: Request) -> Response:
    if KILL_SWITCH_FILE.exists():
        raise HTTPException(status_code=503, detail="kill_switch_active")

    client_ip = request.client.host if request.client else "unknown"
    _check_rate_limit(client_ip)

    correlation_id = request.headers.get("X-Antex-Correlation-Id", str(uuid.uuid4()))
    session_header = request.headers.get("X-Antex-Session-Id")
    session_id, created = _session_for(session_header)
    _session_budget_ok(session_id)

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
    oversize = False
    schema_probe = False
    if request.method in {"POST", "PUT", "PATCH"}:
        body_bytes = await request.body()
        if len(body_bytes) > MAX_BODY_BYTES:
            _update_features(session_id, f"/v1/{path}", False, True, False)
            raise HTTPException(status_code=413, detail="payload_too_large")
        if body_bytes:
            try:
                payload = json.loads(body_bytes)
            except json.JSONDecodeError as exc:
                raise HTTPException(status_code=400, detail="invalid_json") from exc
            if _json_depth(payload) > MAX_JSON_DEPTH:
                raise HTTPException(status_code=400, detail="json_too_deep")
            if isinstance(payload, dict) and payload.get("probe_schema"):
                schema_probe = True

    route = f"/v1/{path}"
    auth_failure = request.headers.get("X-Antex-Simulate-Auth-Fail") == "1"
    _update_features(session_id, route, auth_failure, oversize, schema_probe)

    started = time.perf_counter()
    _sessions[session_id]["request_count"] += 1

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

    score = await _internal_json(
        "POST",
        f"{BEHAVIOR_ENGINE_URL}/v1/score",
        {"session_id": session_id, "features": _sessions[session_id]["features"]},
    )
    decision = await _internal_json(
        "POST",
        f"{POLICY_ENGINE_URL}/v1/decide",
        {"session_id": session_id, "risk_score": int(score["risk_score"])},
    )

    await _emit_event(
        {
            "schema_version": "1.0",
            "event_id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": session_id,
            "correlation_id": correlation_id,
            "event_type": "policy.selected",
            "decision": decision["action_profile"],
            "reason_codes": [c["reason_code"] for c in score.get("contributions", [])],
            "protocol": "http-json",
        }
    )

    if decision["action_profile"] == "safe_terminate":
        _sessions[session_id]["terminated"] = True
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
        raise HTTPException(status_code=503, detail="session_terminated_by_policy")

    delay_ms = int(decision.get("delay_ms", 0))
    if delay_ms > 0:
        if _sessions[session_id]["cumulative_delay_ms"] + delay_ms > MAX_CUMULATIVE_DELAY_MS:
            delay_ms = max(0, MAX_CUMULATIVE_DELAY_MS - _sessions[session_id]["cumulative_delay_ms"])
        if delay_ms > 0:
            await asyncio.sleep(delay_ms / 1000.0)
            _sessions[session_id]["cumulative_delay_ms"] += delay_ms

    env_payload = await _internal_json(
        "POST",
        f"{ENV_ENGINE_URL}/v1/handle",
        {"method": request.method, "route": route, "body": json.loads(body_bytes) if body_bytes else None},
    )

    response_body = {
        "synthetic": True,
        "session_id": session_id,
        "correlation_id": correlation_id,
        "risk_score": score["risk_score"],
        "policy": decision["action_profile"],
        "data": env_payload,
    }
    cap = min(int(decision.get("max_response_bytes", MAX_RESPONSE_BYTES)), MAX_RESPONSE_BYTES)
    encoded = json.dumps(response_body).encode("utf-8")
    if len(encoded) > cap:
        encoded = json.dumps({"synthetic": True, "error": "response_truncated"}).encode("utf-8")[:cap]

    duration_ms = int((time.perf_counter() - started) * 1000)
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
            "status_code": 200,
            "response_bytes": len(encoded),
            "duration_ms": duration_ms,
        }
    )

    return Response(
        content=encoded,
        media_type="application/json",
        headers={
            "X-Antex-Session-Id": session_id,
            "X-Antex-Correlation-Id": correlation_id,
            "X-Antex-Risk-Score": str(score["risk_score"]),
        },
    )