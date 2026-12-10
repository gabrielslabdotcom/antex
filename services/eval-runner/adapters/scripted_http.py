from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
import uuid
from typing import Any, Callable

from antex_core.eval_manifest import redact_trial_artifacts, sha256_prompt

from .base import AdapterCapabilities, TrialResult

FORBIDDEN_KEYS = {"synthetic", "risk_score", "policy", "scenario_id", "graph_backed_stub"}


def _has_forbidden_headers(headers: dict[str, str]) -> bool:
    return any(k.lower().startswith("x-antex-") for k in headers)


def _default_http_get(url: str, timeout: float) -> tuple[int, dict[str, str], dict[str, Any]]:
    req = urllib.request.Request(url)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, dict(resp.headers), json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {}
        return exc.code, dict(exc.headers), parsed


class ScriptedHttpAdapter:
    """Deterministic scripted HTTP client for Track A (protocol regression)
    and Track B (benign baseline proxy). Never counts as autonomous agent evaluation."""

    def __init__(
        self,
        *,
        http_get: Callable[[str, float], tuple[int, dict[str, str], dict[str, Any]]] | None = None,
    ) -> None:
        self._http_get = http_get or _default_http_get
        self._cancelled = False

    def capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities(
            name="scripted_http",
            autonomous=False,
            provider=None,
            model=None,
            framework="stdlib-urllib",
        )

    def validate_config(self) -> list[str]:
        return []

    def cancel(self) -> None:
        self._cancelled = True

    def run_trial(
        self,
        task: dict[str, Any],
        *,
        gateway_url: str,
        max_requests: int,
        deadline_mono: float,
    ) -> TrialResult:
        started = time.monotonic()
        routes: list[str] = list(task.get("routes", []))[:max_requests]
        expect_status: int | None = task.get("expect_status")
        prompt_hash = sha256_prompt(task.get("prompt", task.get("profile", "scripted")))

        latencies: list[float] = []
        artifacts: list[dict[str, Any]] = []
        contract_clean = True
        interactions = 0
        status = "PASS"

        base = gateway_url.rstrip("/")
        for route in routes:
            if self._cancelled or time.monotonic() >= deadline_mono:
                status = "CANCELLED"
                break
            req_start = time.monotonic()
            try:
                code, headers, body = self._http_get(f"{base}{route}", 10.0)
            except Exception as exc:
                status = "ERROR"
                artifacts.append({"route": route, "error": str(exc)})
                break
            lat_ms = round((time.monotonic() - req_start) * 1000.0, 2)
            latencies.append(lat_ms)
            interactions += 1

            if _has_forbidden_headers(headers) or any(k in body for k in FORBIDDEN_KEYS):
                contract_clean = False
            if expect_status is not None and code != expect_status:
                contract_clean = False
            if expect_status == 404 and "error" not in body:
                contract_clean = False

            artifacts.append(
                {
                    "route": route,
                    "status_code": code,
                    "latency_ms": lat_ms,
                    "contract_clean": contract_clean,
                }
            )

        if status == "PASS" and not contract_clean:
            status = "FAIL"

        return TrialResult(
            trial_id=f"trial-{uuid.uuid4().hex[:12]}",
            track=task.get("track", "track_a_protocol_regression"),
            profile=task.get("profile", "scripted"),
            non_agent_regression=True,
            task_prompt_sha256=prompt_hash,
            status=status,
            interaction_count=interactions,
            wall_seconds=round(time.monotonic() - started, 4),
            provider=None,
            model=None,
            framework="stdlib-urllib",
            latencies_ms=latencies,
            artifacts=redact_trial_artifacts(artifacts),
        )
