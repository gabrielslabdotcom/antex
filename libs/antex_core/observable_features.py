from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Any

DETAIL_ROUTE_TEMPLATES = frozenset(
    {
        "/v1/users/{id}",
        "/v1/services/{id}",
        "/v1/docs/{slug}",
        "/v1/tickets/{id}",
    }
)


@dataclass(frozen=True)
class RequestObservation:
    method: str
    route: str
    status_code: int
    oversize: bool = False
    malformed: bool = False
    auth_denied: bool = False
    internal_meta: dict[str, Any] | None = None


def classify_observation(obs: RequestObservation) -> list[tuple[str, float, str]]:
    """Map an observed HTTP interaction to incremental behavioral feature bumps
    and human-readable reason codes. Deterministic and provider-neutral."""
    bumps: list[tuple[str, float, str]] = []

    if obs.oversize or obs.status_code == 413:
        bumps.append(("oversized_payload_attempt", 1.0, "OVERSIZE_ATTEMPT"))

    if obs.malformed:
        bumps.append(("malformed_request_count", 1.0, "MALFORMED_REQUEST"))

    if obs.auth_denied or obs.status_code == 401:
        bumps.append(("auth_failure_burst", 1.0, "AUTH_PROBE_BURST"))

    route_matched = (obs.internal_meta or {}).get("route_matched")
    if obs.status_code == 404 and route_matched in DETAIL_ROUTE_TEMPLATES:
        bumps.append(("parameter_fuzzing", 1.0, "INVALID_OBJECT_REF"))

    if obs.status_code == 405:
        bumps.append(("parameter_fuzzing", 1.0, "METHOD_ANOMALY"))

    return bumps


def apply_feature_decay(
    features: dict[str, float],
    elapsed_seconds: float,
    half_life_seconds: float,
    *,
    exempt_keys: frozenset[str] = frozenset({"route_enumeration_rate"}),
) -> None:
    """Apply exponential decay in-place to accumulated behavioral counters."""
    if elapsed_seconds <= 0.0 or half_life_seconds <= 0.0:
        return
    factor = math.pow(0.5, elapsed_seconds / half_life_seconds)
    for key, val in list(features.items()):
        if key in exempt_keys:
            continue
        decayed = val * factor
        features[key] = 0.0 if decayed < 1e-6 else decayed


def deterministic_jitter_ms(
    session_id: str,
    request_count: int,
    max_jitter_ms: int,
) -> int:
    """Deterministic, bounded jitter in [0, max_jitter_ms] derived from session and request count."""
    if max_jitter_ms <= 0:
        return 0
    digest = hashlib.sha256(f"{session_id}:{request_count}".encode("utf-8")).digest()
    raw = int.from_bytes(digest[:4], "big")
    return raw % (max_jitter_ms + 1)
