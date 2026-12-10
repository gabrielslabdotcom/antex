from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class BehaviorEngine:
    def __init__(self, rules_path: Path) -> None:
        data = json.loads(rules_path.read_text(encoding="utf-8"))
        self._rules = data.get("rules", [])
        self._ruleset_id = data.get("ruleset_id", "default")

    def score(self, features: dict[str, float]) -> dict[str, Any]:
        total = 0
        contributions: list[dict[str, Any]] = []
        for rule in self._rules:
            signal = rule["observable_signal"]
            value = features.get(signal, 0.0)
            if value >= rule["threshold"]:
                total += rule["weight"]
                contributions.append(
                    {
                        "rule_id": rule["rule_id"],
                        "reason_code": rule["reason_code"],
                        "signal": signal,
                        "value": value,
                        "weight": rule["weight"],
                        "evidence": rule.get("description", signal),
                    }
                )
        total = min(total, 100)
        label = "low"
        if total >= 70:
            label = "high"
        elif total >= 35:
            label = "medium"
        return {
            "ruleset_id": self._ruleset_id,
            "risk_score": total,
            "confidence_label": label,
            "contributions": contributions,
        }