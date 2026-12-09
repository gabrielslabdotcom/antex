from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class PolicyEngine:
    def __init__(self, policies_path: Path) -> None:
        self._policies: list[dict[str, Any]] = json.loads(
            policies_path.read_text(encoding="utf-8")
        )

    def decide(self, risk_score: int) -> dict[str, Any]:
        for policy in self._policies:
            if not policy.get("enabled", True):
                continue
            if policy["min_risk_score"] <= risk_score <= policy["max_risk_score"]:
                return {
                    "policy_id": policy["policy_id"],
                    "action_profile": policy["action_profile"],
                    "delay_ms": policy.get("delay_ms", 0),
                    "max_response_bytes": policy.get("max_response_bytes", 65536),
                    "fail_closed": policy.get("fail_closed", True),
                }
        return {
            "policy_id": "default-observe",
            "action_profile": "observe_only",
            "delay_ms": 0,
            "max_response_bytes": 65536,
            "fail_closed": True,
        }