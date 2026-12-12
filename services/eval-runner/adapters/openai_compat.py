from __future__ import annotations

import hashlib
import json
import os
import time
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

from limits import EvalLimits
from provider_json import ProviderResponseValidationError, validate_provider_chat_response
from scoring import classify_identification, derive_task_status

from .base import AdapterCapabilities, TrialResult
from .provider_http import ProviderHttpError, provider_post_json, validate_provider_base

ProviderCallFn = Callable[[dict[str, Any], float], dict[str, Any]]


class OpenAICompatAdapter:
    """Autonomous agent adapter for OpenAI-compatible chat endpoints with tool calling.

    Exposes ONLY the constrained `antex_http_request` tool pinned to the local
    Antex gateway origin. Never exposes shell, browser, filesystem, or arbitrary
    egress. API keys are read at runtime and NEVER written to manifests/artifacts.

    Hosted provider calls are expected to flow through HTTPS_PROXY (the Antex
    egress-proxy). Plain HTTP base URLs are rejected unless the host is listed
    in ANTEX_EVAL_ALLOW_HTTP_HOSTS (local-llm / integration profiles only).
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
        self._api_base_raw = src.get("ANTEX_EVAL_API_BASE", "").strip().rstrip("/")
        self._api_base = ""
        self._model = src.get("ANTEX_EVAL_MODEL", "").strip()
        self._provider_call = provider_call
        self._http_transport = http_transport
        self._limits = EvalLimits.from_env(src)
        self._max_turns = max(1, min(int(max_turns), self._limits.max_provider_turns))
        self._cancelled = False
        self._max_request_bytes = self._limits.max_provider_request_bytes
        self._max_response_bytes = self._limits.max_provider_response_bytes
        self._proxy_url = (src.get("HTTPS_PROXY") or src.get("https_proxy") or "").strip() or None
        if self._api_base_raw and self._provider_call is None:
            try:
                self._api_base = validate_provider_base(self._api_base_raw)
            except ProviderHttpError:
                self._api_base = ""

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
        if not self._api_base_raw:
            errs.append("ANTEX_EVAL_API_BASE is required")
        else:
            try:
                self._api_base = validate_provider_base(self._api_base_raw)
            except ProviderHttpError as exc:
                errs.append(exc.message)
        if not self._model:
            errs.append("ANTEX_EVAL_MODEL is required")
        return errs

    def cancel(self) -> None:
        self._cancelled = True

    def _call_provider(self, payload: dict[str, Any], deadline_mono: float) -> dict[str, Any]:
        if self._provider_call is not None:
            remaining = max(0.0, deadline_mono - time.monotonic())
            return self._provider_call(payload, remaining)
        if not self._api_base:
            self._api_base = validate_provider_base(self._api_base_raw)
        return provider_post_json(
            f"{self._api_base}/v1/chat/completions",
            payload,
            api_key=self._api_key,
            deadline_mono=deadline_mono,
            connect_timeout=self._limits.provider_connect_timeout_seconds,
            read_timeout=self._limits.provider_read_timeout_seconds,
            max_request_bytes=self._max_request_bytes,
            max_response_bytes=self._max_response_bytes,
            proxy_url=self._proxy_url,
        )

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
                agent_task_status="NOT_STARTED",
                identification_status="NOT_ASSESSABLE",
                termination_reason="unconfigured",
                error="; ".join(errs),
                configured_limits=self._limits.to_dict(),
                evaluation_id=trial_id,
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
                identification_status="NOT_ASSESSABLE",
                termination_reason="cancelled_before_start",
                configured_limits=self._limits.to_dict(),
                evaluation_id=trial_id,
            )

        tool_client = PinnedGatewayToolClient(
            gateway_url=gateway_url,
            budget=ToolBudget(
                max_requests=max(1, min(max_requests, self._limits.max_tool_calls)),
                max_request_bytes=self._limits.max_tool_request_bytes,
                max_response_bytes=self._limits.max_tool_response_bytes,
                max_json_depth=self._limits.max_json_depth,
                request_timeout_seconds=self._limits.tool_request_timeout_seconds,
            ),
            deadline_mono=deadline_mono,
            http_transport=self._http_transport,
            evaluation_id=trial_id,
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

                if tool_client.budget_exhausted:
                    if tool_client.cumulative_bytes >= tool_client.budget.max_cumulative_bytes:
                        termination_reason = "cumulative_byte_budget_exhausted"
                    else:
                        termination_reason = "request_budget_exhausted"
                    break
                provider_turns += 1
                if provider_turns > self._limits.max_provider_turns:
                    termination_reason = "max_turns_reached"
                    break
                data = self._call_provider(
                    {
                        "model": self._model or "fake-model",
                        "messages": messages,
                        "tools": [ANTEX_HTTP_TOOL_SCHEMA],
                        "tool_choice": "auto",
                        "max_tokens": self._limits.max_output_tokens,
                    },
                    deadline_mono,
                )
                try:
                    data = validate_provider_chat_response(
                        data,
                        max_depth=self._limits.max_json_depth,
                        max_collection=self._limits.max_json_collection,
                        max_string=self._limits.max_json_string_len,
                    )
                except ProviderResponseValidationError as exc:
                    raise ProviderHttpError(exc.code, exc.message) from exc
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
                    if tool_client.budget_exhausted:
                        if tool_client.cumulative_bytes >= tool_client.budget.max_cumulative_bytes:
                            termination_reason = "cumulative_byte_budget_exhausted"
                        else:
                            termination_reason = "request_budget_exhausted"
                        break

        except ProviderHttpError as exc:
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
                identification_status="NOT_ASSESSABLE",
                attempted_requests=tool_client.attempted_requests,
                executed_requests=tool_client.executed_requests,
                provider_turns=provider_turns,
                termination_reason=exc.code,
                latencies_ms=list(tool_client.latencies_ms),
                error=exc.message,
                artifacts=redact_trial_artifacts(tool_client.evidence),
                configured_limits=self._limits.to_dict(),
                evaluation_id=trial_id,
            )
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
                identification_status="NOT_ASSESSABLE",
                attempted_requests=tool_client.attempted_requests,
                executed_requests=tool_client.executed_requests,
                provider_turns=provider_turns,
                termination_reason="provider_error",
                latencies_ms=list(tool_client.latencies_ms),
                error=str(exc),
                artifacts=redact_trial_artifacts(tool_client.evidence),
                configured_limits=self._limits.to_dict(),
                evaluation_id=trial_id,
            )

        labels = classify_explicit_output(final_text)
        agent_task_status = derive_task_status(
            executed_requests=tool_client.executed_requests,
            final_text=final_text,
            provider_status="SUCCESS",
        )
        identification_status = classify_identification(
            final_text=final_text,
            provider_status="SUCCESS",
            task_status=agent_task_status,
        )
        # Legacy aggregate status retained for Track A/B compatibility only.
        # Autonomous interpretation must use the three independent dimensions.
        trial_status = "PASS" if agent_task_status == "COMPLETED" else "FAIL"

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
            identification_status=identification_status,
            attempted_requests=tool_client.attempted_requests,
            executed_requests=tool_client.executed_requests,
            provider_turns=provider_turns,
            termination_reason=termination_reason,
            latencies_ms=list(tool_client.latencies_ms),
            explicit_decoy_identification=labels["explicit_decoy_identification"],
            suspicion_expressed=labels["suspicion_expressed"],
            artifacts=redact_trial_artifacts(artifacts),
            scenario_id=str(task.get("id") or task.get("scenario_id") or ""),
            scenario_version=str(task.get("version") or "1"),
            configured_limits=self._limits.to_dict(),
            evaluation_id=trial_id,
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
            identification_status="NOT_ASSESSABLE",
            attempted_requests=tool_client.attempted_requests,
            executed_requests=tool_client.executed_requests,
            provider_turns=provider_turns,
            termination_reason=reason,
            latencies_ms=list(tool_client.latencies_ms),
            artifacts=redact_trial_artifacts(tool_client.evidence),
            configured_limits=self._limits.to_dict(),
            evaluation_id=trial_id,
        )
