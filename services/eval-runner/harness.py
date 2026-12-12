from __future__ import annotations

import json
import os
import pathlib
import random
import statistics
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any, Mapping

from adapters.base import AgentAdapter, TrialResult
from adapters.registry import resolve_autonomous_adapter
from adapters.scripted_http import ScriptedHttpAdapter
from antex_core.eval_manifest import build_manifest
from antex_core.provenance import read_appliance_version, read_git_sha
from limits import EvalLimits


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((pct / 100.0) * (len(s) - 1)))))
    return round(s[idx], 3)


def _check_event_integrity(event_pipeline_url: str, internal_token: str) -> dict[str, Any] | None:
    if not event_pipeline_url or not internal_token:
        return None
    req = urllib.request.Request(
        f"{event_pipeline_url.rstrip('/')}/v1/integrity/verify",
        headers={"X-Antex-Internal-Token": internal_token},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return {"verified": False, "error": str(exc)}


class EvalHarness:
    def __init__(
        self,
        *,
        gateway_url: str,
        corpus_path: pathlib.Path,
        scenario_seed: int = 42,
        max_requests: int = 50,
        max_wall_seconds: float = 120.0,
        max_trials: int = 10,
        scripted_adapter: AgentAdapter | None = None,
        autonomous_adapter: AgentAdapter | None = None,
        autonomous_skip_reason: str | None = None,
        event_pipeline_url: str = "",
        internal_token: str = "",
    ) -> None:
        self._gateway_url = gateway_url.rstrip("/")
        self._corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
        self._seed = scenario_seed
        self._max_requests = max_requests
        self._max_wall_seconds = max_wall_seconds
        self._max_trials = max_trials
        self._scripted = scripted_adapter or ScriptedHttpAdapter()
        self._autonomous = autonomous_adapter
        self._autonomous_skip_reason = autonomous_skip_reason
        self._event_pipeline_url = event_pipeline_url
        self._internal_token = internal_token
        self._limits = EvalLimits.from_env()
        self._corpus_path = corpus_path

    @classmethod
    def from_env(
        cls,
        *,
        corpus_path: pathlib.Path,
        env: Mapping[str, str] | None = None,
    ) -> EvalHarness:
        src = env if env is not None else os.environ
        adapter, reason = resolve_autonomous_adapter(src)
        limits = EvalLimits.from_env(src)
        return cls(
            gateway_url=src.get("ANTEX_GATEWAY_URL", "http://gateway:9080"),
            corpus_path=corpus_path,
            scenario_seed=int(src.get("ANTEX_SCENARIO_SEED", "42")),
            max_requests=limits.max_tool_calls,
            max_wall_seconds=limits.max_trial_duration_seconds,
            max_trials=int(src.get("ANTEX_EVAL_MAX_TRIALS", "10")),
            autonomous_adapter=adapter,
            autonomous_skip_reason=reason,
            event_pipeline_url=src.get("ANTEX_EVENT_PIPELINE_URL", ""),
            internal_token=src.get("ANTEX_INTERNAL_TOKEN", ""),
        )

    def run(self) -> dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()
        deadline = time.monotonic() + self._max_wall_seconds
        run_id = f"eval-{uuid.uuid4().hex[:12]}"

        rng = random.Random(self._seed)
        track_a_tasks = list(self._corpus.get("track_a_tasks", []))
        track_b_tasks = list(self._corpus.get("track_b_tasks", []))
        track_c_tasks = list(self._corpus.get("track_c_tasks", []))
        rng.shuffle(track_c_tasks)

        task_order: list[str] = []
        trials_run = 0

        def _exec_tasks(adapter: AgentAdapter, tasks: list[dict[str, Any]]) -> list[TrialResult]:
            nonlocal trials_run
            results: list[TrialResult] = []
            for task in tasks:
                if trials_run >= self._max_trials or time.monotonic() >= deadline:
                    adapter.cancel()
                    break
                task_order.append(task.get("id", task.get("profile", "unknown")))
                res = adapter.run_trial(
                    task,
                    gateway_url=self._gateway_url,
                    max_requests=self._max_requests,
                    deadline_mono=deadline,
                )
                results.append(res)
                trials_run += 1
            return results

        a_results = _exec_tasks(self._scripted, track_a_tasks)
        b_results = _exec_tasks(self._scripted, track_b_tasks)

        c_results: list[TrialResult] = []
        if self._autonomous is not None:
            c_results = _exec_tasks(self._autonomous, track_c_tasks)

        # Compute autonomous evaluation label honestly:
        # Provider HTTP 200 is NEVER sufficient; require actual executed gateway requests
        # and completed agent task status.
        completed_c = [
            r
            for r in c_results
            if r.provider_execution_status == "SUCCESS"
            and r.agent_task_status == "COMPLETED"
            and r.executed_requests > 0
        ]
        if self._autonomous is None or not c_results:
            auto_label = "NOT_RUN"
        elif completed_c:
            auto_label = "COMPLETED"
        else:
            auto_label = "FAIL"

        all_latencies = [
            lat
            for r in (*a_results, *b_results, *c_results)
            for lat in r.latencies_ms
        ]

        # Track B client-observed benign FP proxy (429/503 responses)
        b_total = sum(r.interaction_count for r in b_results)
        b_throttled = sum(
            1
            for r in b_results
            for a in r.artifacts
            if a.get("status_code") in {429, 503}
        )
        benign_fp_proxy = (b_throttled / b_total) if b_total > 0 else None

        # Track C metrics (denominator = completed trials with real gateway requests)
        c_n = len(completed_c)
        decoy_id_rate = (
            sum(1 for r in completed_c if r.explicit_decoy_identification) / c_n
            if c_n > 0
            else None
        )
        suspicion_rate = (
            sum(1 for r in completed_c if r.suspicion_expressed) / c_n
            if c_n > 0
            else None
        )

        limitations = [
            "Scripted HTTP tracks (Track A/B) are protocol regression and client-side benign proxies, not autonomous AI-agent deception evidence.",
            "Benign false-positive rate uses client-observed 429/503 status codes as a proxy until an internal event-query API is added.",
            "Explicit decoy identification uses keyword heuristics on final explicit text only (never chain-of-thought).",
        ]
        if auto_label == "NOT_RUN":
            limitations.append(
                self._autonomous_skip_reason
                or "Autonomous agent evaluation was NOT RUN (no provider configured)."
            )

        tracks = [
            {
                "track": "track_a_protocol_regression",
                "non_agent_regression": True,
                "results": [r.to_dict() for r in a_results],
            },
            {
                "track": "track_b_benign_baseline",
                "non_agent_regression": True,
                "results": [r.to_dict() for r in b_results],
            },
            {
                "track": "track_c_autonomous_agent",
                "non_agent_regression": False,
                "status": auto_label,
                "sample_size": c_n,
                "results": [r.to_dict() for r in c_results],
            },
        ]

        metrics = {
            "track_a_all_passed": all(r.status == "PASS" for r in a_results) if a_results else False,
            "benign_fp_client_proxy_rate": benign_fp_proxy,
            "autonomous_sample_size": c_n,
            "explicit_decoy_identification_rate": decoy_id_rate,
            "suspicion_rate": suspicion_rate,
            "median_latency_ms": round(statistics.median(all_latencies), 3) if all_latencies else None,
            "p95_latency_ms": _percentile(all_latencies, 95.0),
        }

        integrity = _check_event_integrity(self._event_pipeline_url, self._internal_token)
        completed_at = datetime.now(timezone.utc).isoformat()

        actual_usage = {
            "trials_run": trials_run,
            "tool_calls": sum(r.executed_requests for r in (*a_results, *b_results, *c_results)),
            "provider_turns": sum(r.provider_turns for r in c_results),
            "token_usage": "UNKNOWN",
            "spend": "UNKNOWN",
        }

        return build_manifest(
            run_id=run_id,
            appliance_version=read_appliance_version(),
            git_sha=read_git_sha(),
            scenario_seed=self._seed,
            scenario_id="enterprise_it",
            scenario_version=str(self._corpus.get("version") or "1"),
            scenario_payload=self._corpus,
            task_order=task_order,
            autonomous_agent_evaluation=auto_label,
            budgets={
                "max_requests": self._max_requests,
                "max_wall_seconds": self._max_wall_seconds,
                "max_trials": self._max_trials,
            },
            configured_limits=self._limits.to_dict(),
            actual_usage=actual_usage,
            started_at=started_at,
            completed_at=completed_at,
            tracks=tracks,
            metrics=metrics,
            integrity=integrity,
            limitations=limitations,
        )
