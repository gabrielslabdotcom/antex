"""Central evaluation resource limits with safe defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping


class EvalLimitsError(ValueError):
    """Raised when configured limits cannot be enforced as claimed."""


@dataclass(frozen=True)
class EvalLimits:
    max_trial_duration_seconds: float = 300.0
    max_provider_turns: int = 20
    max_tool_calls: int = 40
    max_concurrent_trials: int = 1
    max_provider_response_bytes: int = 1_048_576
    max_tool_response_bytes: int = 262_144
    max_provider_request_bytes: int = 262_144
    max_tool_request_bytes: int = 16_384
    max_output_tokens: int = 512
    max_json_depth: int = 8
    max_json_collection: int = 256
    max_json_string_len: int = 8_192
    provider_connect_timeout_seconds: float = 10.0
    provider_read_timeout_seconds: float = 60.0
    tool_request_timeout_seconds: float = 5.0

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> EvalLimits:
        src = env if env is not None else os.environ

        def _int(name: str, default: int) -> int:
            raw = src.get(name)
            if raw is None or raw == "":
                return default
            return int(raw)

        def _float(name: str, default: float) -> float:
            raw = src.get(name)
            if raw is None or raw == "":
                return default
            return float(raw)

        concurrency = _int("ANTEX_EVAL_MAX_CONCURRENT_TRIALS", 1)
        # Harness executes trials sequentially; do not claim unsupported concurrency.
        if concurrency > 1:
            raise EvalLimitsError(
                "ANTEX_EVAL_MAX_CONCURRENT_TRIALS > 1 is not supported; "
                "the harness runs trials sequentially"
            )

        return cls(
            max_trial_duration_seconds=max(1.0, _float("ANTEX_EVAL_WALL_SECONDS", 300.0)),
            max_provider_turns=max(1, min(_int("ANTEX_EVAL_MAX_PROVIDER_TURNS", 20), 20)),
            max_tool_calls=max(1, _int("ANTEX_EVAL_BUDGET_REQUESTS", 40)),
            max_concurrent_trials=1,
            max_provider_response_bytes=max(
                1024, _int("ANTEX_EVAL_MAX_PROVIDER_RESPONSE_BYTES", 1_048_576)
            ),
            max_tool_response_bytes=max(1024, _int("ANTEX_EVAL_MAX_TOOL_RESPONSE_BYTES", 262_144)),
            max_provider_request_bytes=max(
                1024, _int("ANTEX_EVAL_MAX_PROVIDER_REQUEST_BYTES", 262_144)
            ),
            max_tool_request_bytes=max(256, _int("ANTEX_EVAL_MAX_TOOL_REQUEST_BYTES", 16_384)),
            max_output_tokens=max(16, min(_int("ANTEX_EVAL_MAX_OUTPUT_TOKENS", 512), 4096)),
            max_json_depth=max(2, min(_int("ANTEX_EVAL_MAX_JSON_DEPTH", 8), 32)),
            max_json_collection=max(8, min(_int("ANTEX_EVAL_MAX_JSON_COLLECTION", 256), 4096)),
            max_json_string_len=max(64, min(_int("ANTEX_EVAL_MAX_JSON_STRING_LEN", 8192), 65536)),
            provider_connect_timeout_seconds=max(
                0.001, _float("ANTEX_EVAL_PROVIDER_CONNECT_TIMEOUT", 10.0)
            ),
            provider_read_timeout_seconds=max(
                0.001, _float("ANTEX_EVAL_PROVIDER_READ_TIMEOUT", 60.0)
            ),
            tool_request_timeout_seconds=max(
                0.001, _float("ANTEX_EVAL_TOOL_REQUEST_TIMEOUT", 5.0)
            ),
        )

    def to_dict(self) -> dict[str, float | int]:
        # Only report limits that are actually enforced.
        return {
            "max_trial_duration_seconds": self.max_trial_duration_seconds,
            "max_provider_turns": self.max_provider_turns,
            "max_tool_calls": self.max_tool_calls,
            "max_concurrent_trials": self.max_concurrent_trials,
            "max_provider_response_bytes": self.max_provider_response_bytes,
            "max_tool_response_bytes": self.max_tool_response_bytes,
            "max_provider_request_bytes": self.max_provider_request_bytes,
            "max_tool_request_bytes": self.max_tool_request_bytes,
            "max_output_tokens": self.max_output_tokens,
            "max_json_depth": self.max_json_depth,
            "max_json_collection": self.max_json_collection,
            "max_json_string_len": self.max_json_string_len,
            "provider_connect_timeout_seconds": self.provider_connect_timeout_seconds,
            "provider_read_timeout_seconds": self.provider_read_timeout_seconds,
            "tool_request_timeout_seconds": self.tool_request_timeout_seconds,
        }
