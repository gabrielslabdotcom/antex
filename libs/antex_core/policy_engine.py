from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ALLOWED_ACTION_PROFILES: frozenset[str] = frozenset(
    {
        "observe_only",
        "standard_decoy",
        "bounded_delay",
        "throttle",
        "safe_terminate",
    }
)


class PolicyEngine:
    def __init__(self, policies_path: Path) -> None:
        self._policies: list[dict[str, Any]] = json.loads(
            policies_path.read_text(encoding="utf-8")
        )

    def decide(self, risk_score: int) -> dict[str, Any]:
        if not isinstance(risk_score, int) or risk_score < 0 or risk_score > 100:
            return {
                "policy_id": "fail-closed-invalid-score",
                "action_profile": "safe_terminate",
                "delay_ms": 0,
                "max_response_bytes": 65536,
                "fail_closed": True,
                "policy_matched": False,
            }

        for policy in self._policies:
            if not policy.get("enabled", True):
                continue
            if policy["min_risk_score"] <= risk_score <= policy["max_risk_score"]:
                profile = policy.get("action_profile")
                if profile not in ALLOWED_ACTION_PROFILES:
                    return {
                        "policy_id": policy.get("policy_id", "fail-closed-unknown-profile"),
                        "action_profile": "safe_terminate",
                        "delay_ms": 0,
                        "max_response_bytes": 65536,
                        "fail_closed": True,
                        "policy_matched": False,
                    }
                return {
                    "policy_id": policy["policy_id"],
                    "action_profile": profile,
                    "delay_ms": policy.get("delay_ms", 0),
                    "max_response_bytes": policy.get("max_response_bytes", 65536),
                    "fail_closed": policy.get("fail_closed", True),
                    "policy_matched": True,
                }

        # Fail-closed when no enabled policy band matches the score.
        return {
            "policy_id": "fail-closed-unmatched",
            "action_profile": "safe_terminate",
            "delay_ms": 0,
            "max_response_bytes": 65536,
            "fail_closed": True,
            "policy_matched": False,
        }
