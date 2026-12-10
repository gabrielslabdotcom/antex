from __future__ import annotations

"""Isolated behavior/policy test harness for unit tests only.

Must NEVER be imported by apps/gateway/main.py or any production deception listener.
"""

from pathlib import Path
from typing import Any

from antex_core.behavior_engine import BehaviorEngine
from antex_core.observable_features import RequestObservation, apply_feature_decay, classify_observation
from antex_core.policy_engine import PolicyEngine


def evaluate_observation_sequence(
    observations: list[RequestObservation],
    *,
    rules_path: Path,
    policies_path: Path,
    step_seconds: float = 0.0,
    half_life_seconds: float = 300.0,
) -> dict[str, Any]:
    """Deterministically replay a sequence of RequestObservations through
    feature extraction, optional decay, BehaviorEngine, and PolicyEngine."""
    behavior = BehaviorEngine(rules_path)
    policy = PolicyEngine(policies_path)

    routes: set[str] = set()
    features: dict[str, float] = {
        "route_enumeration_rate": 0.0,
        "auth_failure_burst": 0.0,
        "oversized_payload_attempt": 0.0,
        "parameter_fuzzing": 0.0,
        "malformed_request_count": 0.0,
    }
    observed_reasons: list[str] = []

    for idx, obs in enumerate(observations):
        if idx > 0 and step_seconds > 0.0:
            apply_feature_decay(features, step_seconds, half_life_seconds)
        routes.add(obs.route)
        features["route_enumeration_rate"] = float(len(routes))
        for signal, delta, reason in classify_observation(obs):
            features[signal] = features.get(signal, 0.0) + delta
            observed_reasons.append(reason)

    score = behavior.score(features)
    decision = policy.decide(int(score["risk_score"]))
    return {
        "features": features,
        "observed_reasons": observed_reasons,
        "score": score,
        "decision": decision,
    }
