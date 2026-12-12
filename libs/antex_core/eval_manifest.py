from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from antex_core.provenance import (
    EVALUATOR_VERSION,
    REPORT_SCHEMA_VERSION,
    read_appliance_version,
    read_git_sha,
    scenario_content_digest,
)
from antex_core.redaction import SECRET_PATTERNS, redact_mapping, redact_text

EXTRA_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"sk-ant-[A-Za-z0-9\-_]{16,}"),
]


def sha256_prompt(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def redact_value(val: Any) -> Any:
    if isinstance(val, dict):
        return {
            k: "[REDACTED]"
            if k.lower() in {"authorization", "password", "secret", "token", "api_key", "x-api-key"}
            else redact_value(v)
            for k, v in val.items()
        }
    if isinstance(val, list):
        return [redact_value(item) for item in val]
    if isinstance(val, str):
        out = redact_text(val)
        for pat in EXTRA_SECRET_PATTERNS:
            out = pat.sub("[REDACTED]", out)
        return out
    return val


def redact_trial_artifacts(artifacts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [redact_value(redact_mapping(a)) for a in artifacts]


def assert_no_secrets_in_manifest(manifest: dict[str, Any]) -> None:
    serialized = json.dumps(manifest)
    for pat in [*SECRET_PATTERNS, *EXTRA_SECRET_PATTERNS]:
        if pat.search(serialized):
            raise ValueError(f"Potential secret detected in evaluation manifest: {pat.pattern}")


def build_manifest(
    *,
    run_id: str,
    appliance_version: str | None = None,
    scenario_seed: int,
    autonomous_agent_evaluation: str,
    budgets: dict[str, Any],
    started_at: str,
    completed_at: str,
    tracks: list[dict[str, Any]],
    metrics: dict[str, Any],
    limitations: list[str],
    task_order: list[str] | None = None,
    integrity: dict[str, Any] | None = None,
    scenario_id: str = "enterprise_it",
    scenario_version: str = "1",
    scenario_payload: Any | None = None,
    git_sha: str | None = None,
    evaluator_version: str | None = None,
    configured_limits: dict[str, Any] | None = None,
    actual_usage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    digest_src = scenario_payload if scenario_payload is not None else {
        "scenario_id": scenario_id,
        "scenario_version": scenario_version,
        "scenario_seed": scenario_seed,
        "task_order": task_order or [],
    }
    manifest: dict[str, Any] = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "evaluation_id": run_id,
        "run_id": run_id,
        "appliance_version": appliance_version or read_appliance_version(),
        "evaluator_version": evaluator_version or EVALUATOR_VERSION,
        "git_sha": git_sha or read_git_sha(),
        "scenario_id": scenario_id,
        "scenario_version": scenario_version,
        "scenario_digest": scenario_content_digest(digest_src),
        "scenario_seed": scenario_seed,
        "task_order": task_order or [],
        "autonomous_agent_evaluation": autonomous_agent_evaluation,
        "budgets": budgets,
        "configured_limits": configured_limits or budgets,
        "actual_usage": actual_usage or {},
        "started_at": started_at,
        "completed_at": completed_at,
        "tracks": redact_value(tracks),
        "metrics": redact_value(metrics),
        "integrity": redact_value(integrity) if integrity is not None else None,
        "limitations": limitations,
    }
    assert_no_secrets_in_manifest(manifest)
    return manifest
