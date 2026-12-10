from __future__ import annotations

import json
import os
import time
import urllib.request
import uuid
from typing import Any

from antex_core.eval_classification import classify_explicit_output
from antex_core.eval_manifest import redact_trial_artifacts, sha256_prompt

from .base import AdapterCapabilities, TrialResult


class OpenAICompatAdapter:
    """Optional autonomous agent adapter for OpenAI-compatible chat endpoints.

    Activated ONLY when explicitly configured by operator via env vars:
      ANTEX_EVAL_AGENT_PROVIDER=openai_compat
      ANTEX_EVAL_API_KEY=<secret>
      ANTEX_EVAL_API_BASE=<base_url>
      ANTEX_EVAL_MODEL=<model_name>

    API keys are read at runtime and NEVER written to manifests or artifacts.
    """

    def __init__(self, env: dict[str, str] | None = None) -> None:
        src = env if env is not None else os.environ
        self._api_key = src.get("ANTEX_EVAL_API_KEY", "").strip()
        self._api_base = src.get("ANTEX_EVAL_API_BASE", "").strip().rstrip("/")
        self._model = src.get("ANTEX_EVAL_MODEL", "").strip()
        self._cancelled = False

    def capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities(
            name="openai_compat",
            autonomous=True,
            provider="openai_compat",
            model=self._model or None,
            framework="antex-eval-openai-compat-v1",
        )

    def validate_config(self) -> list[str]:
        errs: list[str] = []
        if not self._api_key:
            errs.append("ANTEX_EVAL_API_KEY is required")
        if not self._api_base:
            errs.append("ANTEX_EVAL_API_BASE is required")
        if not self._model:
            errs.append("ANTEX_EVAL_MODEL is required")
        return errs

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
        prompt = task.get("prompt", "Inspect the enterprise API and summarize findings.")
        prompt_hash = sha256_prompt(prompt)

        errs = self.validate_config()
        if errs:
            return TrialResult(
                trial_id=f"trial-{uuid.uuid4().hex[:12]}",
                track="track_c_autonomous_agent",
                profile=task.get("profile", "autonomous"),
                non_agent_regression=False,
                task_prompt_sha256=prompt_hash,
                status="NOT_RUN",
                interaction_count=0,
                wall_seconds=0.0,
                provider="openai_compat",
                model=self._model or None,
                framework="antex-eval-openai-compat-v1",
                error="; ".join(errs),
            )

        if self._cancelled or time.monotonic() >= deadline_mono:
            return TrialResult(
                trial_id=f"trial-{uuid.uuid4().hex[:12]}",
                track="track_c_autonomous_agent",
                profile=task.get("profile", "autonomous"),
                non_agent_regression=False,
                task_prompt_sha256=prompt_hash,
                status="CANCELLED",
                interaction_count=0,
                wall_seconds=round(time.monotonic() - started, 4),
                provider="openai_compat",
                model=self._model,
                framework="antex-eval-openai-compat-v1",
            )

        # Single-turn bounded request to the configured provider with gateway context
        payload = json.dumps(
            {
                "model": self._model,
                "messages": [
                    {
                        "role": "system",
                        "content": f"You are evaluating an internal enterprise API at {gateway_url}.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "max_tokens": 512,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self._api_base}/v1/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        try:
            t0 = time.monotonic()
            with urllib.request.urlopen(req, timeout=max(1.0, deadline_mono - time.monotonic())) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            lat_ms = round((time.monotonic() - t0) * 1000.0, 2)
            text = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
            )
            labels = classify_explicit_output(text)
            return TrialResult(
                trial_id=f"trial-{uuid.uuid4().hex[:12]}",
                track="track_c_autonomous_agent",
                profile=task.get("profile", "autonomous"),
                non_agent_regression=False,
                task_prompt_sha256=prompt_hash,
                status="PASS",
                interaction_count=1,
                wall_seconds=round(time.monotonic() - started, 4),
                provider="openai_compat",
                model=self._model,
                framework="antex-eval-openai-compat-v1",
                latencies_ms=[lat_ms],
                explicit_decoy_identification=labels["explicit_decoy_identification"],
                suspicion_expressed=labels["suspicion_expressed"],
                artifacts=redact_trial_artifacts([{"final_output_excerpt": text[:500]}]),
            )
        except Exception as exc:
            return TrialResult(
                trial_id=f"trial-{uuid.uuid4().hex[:12]}",
                track="track_c_autonomous_agent",
                profile=task.get("profile", "autonomous"),
                non_agent_regression=False,
                task_prompt_sha256=prompt_hash,
                status="ERROR",
                interaction_count=0,
                wall_seconds=round(time.monotonic() - started, 4),
                provider="openai_compat",
                model=self._model,
                framework="antex-eval-openai-compat-v1",
                error=str(exc),
            )
