from __future__ import annotations

import os
from typing import Mapping

from .base import AgentAdapter
from .openai_compat import OpenAICompatAdapter


def resolve_autonomous_adapter(env: Mapping[str, str] | None = None) -> tuple[AgentAdapter | None, str | None]:
    """Resolve an authorized autonomous AgentAdapter from environment configuration.

    Returns (adapter, reason_if_not_run). Defaults to (None, ...) so autonomous
    evaluation is honestly reported as NOT_RUN when no provider is configured.
    """
    src = env if env is not None else os.environ
    provider = src.get("ANTEX_EVAL_AGENT_PROVIDER", "").strip().lower()
    if not provider or provider == "none":
        return None, "No autonomous agent provider configured (ANTEX_EVAL_AGENT_PROVIDER unset)"

    if provider == "openai_compat":
        adapter = OpenAICompatAdapter(dict(src))
        errs = adapter.validate_config()
        if errs:
            return None, f"openai_compat misconfigured: {'; '.join(errs)}"
        return adapter, None

    return None, f"Unsupported ANTEX_EVAL_AGENT_PROVIDER: {provider!r}"
