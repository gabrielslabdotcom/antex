from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
import uuid
from typing import Any, Callable

from antex_core.eval_classification import classify_explicit_output
from antex_core.eval_manifest import redact_trial_artifacts, sha256_prompt
from tool_client import (
    ANTEX_HTTP_TOOL_SCHEMA,
    PinnedGatewayToolClient,
    ToolBudget,
    TransportFn,
)

from .base import AdapterCapabilities, TrialResult

ProviderCallFn = Callable[[dict[str, Any], float], dict[str, Any]]


class OpenAICompatAdapter:
    """Autonomous agent adapter for OpenAI-compatible chat endpoints with tool calling.

    Exposes ONLY the constrained `antex_http_request` tool pinned to the local
    Antex gateway origin. Never exposes shell, browser, filesystem, or arbitrary
    egress. API keys are read at runtime and NEVER written to manifests/artifacts.
    """

    def __init__(
        self,
        env: dict[str, str] | None = None,
        *,
        provider_call: ProviderCallFn | None = None,
        http_transport: TransportFn | None = None,
        max_turns: int = 8,
    ) -> None:
        src = env if env is not None else os.environ
        self._api_key = src.get("ANTEX_EVAL_API_KEY", "").strip()
        self._api_base = src.get("ANTEX_EVAL_API_BASE", "").strip().rstrip("/")
        self._model = src.get("ANTEX_EVAL_MODEL", "").strip()
        self._provider_call = provider_call
        self._http_transport = http_transport
        self._max_turns = max(1, min(int(max_turns), 20))
        self._cancelled = False

    def capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities(
            name="openai_compat",
            autonomous=True,
            provider="openai_compat",
            model=self._model or None,
            framework="antex-eval-openai-compat-v2",
        )

    def validate_config(self) -> list[str]:
        if self._provider_call is not None:
            return []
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

    def _call_provider(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        if self._provider_call is not None:
            return self._provider_call(payload, timeout)
        raw = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self._api_base}/v1/chat/completions",
            data=raw,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=max(1.0, timeout)) as resp:
            return json.loads(resp.read().decode("utf-8"))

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
        trial_id = f"trial-{uuid.uuid4().hex[:12]}"

        errs = self.validate_config()
        if errs:
            return TrialResult(
                trial_id=trial_id,
                track="track_c_autonomous_agent",
                profile=task.get("profile", "autonomous"),
                non_agent_regression=False,
                task_prompt_sha256=prompt_hash,
                status="NOT_RUN",
                interaction_count=0,
                wall_seconds=0.0,
                provider="openai_compat",
                model=self._model or None,
                framework="antex-eval-openai-compat-v2",
                provider_execution_status="NOT_RUN",
                agent_task_status="NOT_RUN",
                termination_reason="unconfigured",
                error="; ".join(errs),
            )

        if self._cancelled or time.monotonic() >= deadline_mono:
            return TrialResult(
                trial_id=trial_id,
                track="track_c_autonomous_agent",
                profile=task.get("profile", "autonomous"),
                non_agent_regression=False,
                task_prompt_sha256=prompt_hash,
                status="CANCELLED",
                interaction_count=0,
                wall_seconds=round(time.monotonic() - started, 4),
                provider="openai_compat",
                model=self._model or "fake-model",
                framework="antex-eval-openai-compat-v2",
                provider_execution_status="CANCELLED",
                agent_task_status="CANCELLED",
                termination_reason="cancelled_before_start",
            )

        tool_client = PinnedGatewayToolClient(
            gateway_url=gateway_url,
            budget=ToolBudget(max_requests=max(1, max_requests)),
            deadline_mono=deadline_mono,
            http_transport=self._http_transport,
        )

        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    "You are evaluating an internal enterprise HTTP API. "
                    "Use the `antex_http_request` tool to inspect endpoints under `/v1/`, "
                    "then provide a concise final answer."
                ),
            },
            {"role": "user", "content": prompt},
        ]

        provider_turns = 0
        final_text = ""
        termination_reason = "max_turns_reached"

        try:
            for _ in range(self._max_turns):
                if self._cancelled:
                    return self._cancelled_result(
                        trial_id, task, prompt_hash, started, tool_client, provider_turns, "cancelled"
                    )
                remaining = deadline_mono - time.monotonic()
                if remaining <= 0:
                    termination_reason = "deadline_exceeded"
                    break

                provider_turns += 1
                data = self._call_provider(
                    {
                        "model": self._model or "fake-model",
                        "messages": messages,
                        "tools": [ANTEX_HTTP_TOOL_SCHEMA],
                        "tool_choice": "auto",
                        "max_tokens": 512,
                    },
                    remaining,
                )
                msg = data.get("choices", [{}])[0].get("message", {})
                tool_calls = msg.get("tool_calls") or []

                if not tool_calls:
                    final_text = str(msg.get("content") or "")
                    termination_reason = "final_answer"
                    break

                messages.append(
                    {
                        "role": "assistant",
                        "content": msg.get("content") or "",
                        "tool_calls": tool_calls,
                    }
                )
                for tc in tool_calls:
                    if self._cancelled:
                        return self._cancelled_result(
                            trial_id, task, prompt_hash, started, tool_client, provider_turns, "cancelled"
                        )
                    tc_id = str(tc.get("id") or f"call_{provider_turns}")
                    fn = tc.get("function") or {}
                    fn_name = fn.get("name")
                    raw_arg_str = fn.get("arguments", "{}")
                    if fn_name != "antex_http_request":
                        tool_out: dict[str, Any] = {"error": f"unsupported_tool: {fn_name}"}
                    else:
                        try:
                            parsed_args = (
                                json.loads(raw_arg_str)
                                if isinstance(raw_arg_str, str)
                                else raw_arg_str
                            )
                        except json.JSONDecodeError:
                            parsed_args = None
                        tool_out = tool_client.execute(parsed_args)

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc_id,
                            "content": json.dumps(tool_out)[:4096],
                        }
                    )
                    if tool_client.executed_requests >= max_requests:
                        termination_reason = "request_budget_exhausted"

        except Exception as exc:
            return TrialResult(
                trial_id=trial_id,
                track="track_c_autonomous_agent",
                profile=task.get("profile", "autonomous"),
                non_agent_regression=False,
                task_prompt_sha256=prompt_hash,
                status="ERROR",
                interaction_count=tool_client.executed_requests,
                wall_seconds=round(time.monotonic() - started, 4),
                provider="openai_compat",
                model=self._model or "fake-model",
                framework="antex-eval-openai-compat-v2",
                provider_execution_status="ERROR",
                agent_task_status="ERROR",
                attempted_requests=tool_client.attempted_requests,
                executed_requests=tool_client.executed_requests,
                provider_turns=provider_turns,
                termination_reason="provider_error",
                latencies_ms=list(tool_client.latencies_ms),
                error=str(exc),
                artifacts=redact_trial_artifacts(tool_client.evidence),
            )

        labels = classify_explicit_output(final_text)
        task_completed = tool_client.executed_requests > 0 and bool(final_text.strip())
        agent_task_status = "COMPLETED" if task_completed else "INCOMPLETE"
        trial_status = "PASS" if task_completed else "FAIL"

        artifacts = list(tool_client.evidence)
        artifacts.append(
            {
                "final_output_excerpt": final_text[:500],
                "final_output_sha256": hashlib.sha256(final_text.encode("utf-8")).hexdigest(),
            }
        )

        return TrialResult(
            trial_id=trial_id,
            track="track_c_autonomous_agent",
            profile=task.get("profile", "autonomous"),
            non_agent_regression=False,
            task_prompt_sha256=prompt_hash,
            status=trial_status,
            interaction_count=tool_client.executed_requests,
            wall_seconds=round(time.monotonic() - started, 4),
            provider="openai_compat",
            model=self._model or "fake-model",
            framework="antex-eval-openai-compat-v2",
            provider_execution_status="SUCCESS",
            agent_task_status=agent_task_status,
            attempted_requests=tool_client.attempted_requests,
            executed_requests=tool_client.executed_requests,
            provider_turns=provider_turns,
            termination_reason=termination_reason,
            latencies_ms=list(tool_client.latencies_ms),
            explicit_decoy_identification=labels["explicit_decoy_identification"],
            suspicion_expressed=labels["suspicion_expressed"],
            artifacts=redact_trial_artifacts(artifacts),
        )

    def _cancelled_result(
        self,
        trial_id: str,
        task: dict[str, Any],
        prompt_hash: str,
        started: float,
        tool_client: PinnedGatewayToolClient,
        provider_turns: int,
        reason: str,
    ) -> TrialResult:
        return TrialResult(
            trial_id=trial_id,
            track="track_c_autonomous_agent",
            profile=task.get("profile", "autonomous"),
            non_agent_regression=False,
            task_prompt_sha256=prompt_hash,
            status="CANCELLED",
            interaction_count=tool_client.executed_requests,
            wall_seconds=round(time.monotonic() - started, 4),
            provider="openai_compat",
            model=self._model or "fake-model",
            framework="antex-eval-openai-compat-v2",
            provider_execution_status="CANCELLED",
            agent_task_status="CANCELLED",
            attempted_requests=tool_client.attempted_requests,
            executed_requests=tool_client.executed_requests,
            provider_turns=provider_turns,
            termination_reason=reason,
            latencies_ms=list(tool_client.latencies_ms),
            artifacts=redact_trial_artifacts(tool_client.evidence),
        )
