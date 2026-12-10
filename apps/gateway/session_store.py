from __future__ import annotations

import hmac
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Callable


from antex_core.observable_features import (
    RequestObservation,
    apply_feature_decay,
    classify_observation,
)


@dataclass
class SessionRecord:
    session_id: str
    binding_key: str
    created_mono: float
    last_seen_mono: float
    last_feature_mono: float = 0.0
    request_count: int = 0
    cumulative_delay_ms: int = 0
    terminated: bool = False
    routes: set[str] = field(default_factory=set)
    route_overflow_count: int = 0
    features: dict[str, float] = field(
        default_factory=lambda: {
            "route_enumeration_rate": 0.0,
            "auth_failure_burst": 0.0,
            "oversized_payload_attempt": 0.0,
            "parameter_fuzzing": 0.0,
            "malformed_request_count": 0.0,
        }
    )


class SessionCapacityError(Exception):
    pass


class BoundedSessionStore:
    """Single-process CSPRNG session store with client binding, TTL, and LRU caps."""

    def __init__(
        self,
        *,
        max_active_sessions: int,
        max_sessions_per_client: int,
        max_session_seconds: int,
        max_requests_per_session: int,
        max_tracked_routes: int,
        feature_decay_half_life_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_active = max_active_sessions
        self._max_per_client = max_sessions_per_client
        self._max_ttl = float(max_session_seconds)
        self._max_requests = max_requests_per_session
        self._max_tracked_routes = max_tracked_routes
        self._decay_half_life = float(feature_decay_half_life_seconds)
        self._clock = clock
        self._sessions: OrderedDict[str, SessionRecord] = OrderedDict()

    def __len__(self) -> int:
        return len(self._sessions)

    def _is_expired(self, rec: SessionRecord, now: float) -> bool:
        return (now - rec.created_mono) > self._max_ttl

    def sweep_expired(self) -> int:
        now = self._clock()
        expired = [sid for sid, rec in self._sessions.items() if self._is_expired(rec, now)]
        for sid in expired:
            self._sessions.pop(sid, None)
        return len(expired)

    def _client_session_ids(self, binding_key: str) -> list[str]:
        return [
            sid
            for sid, rec in self._sessions.items()
            if hmac.compare_digest(rec.binding_key, binding_key)
        ]

    def get_or_create(
        self,
        cookie_token: str | None,
        binding_key: str,
    ) -> tuple[SessionRecord, bool]:
        """Resolve an existing server-owned session if cookie matches binding_key;
        otherwise mint a fresh CSPRNG session. Never acts as an existence oracle."""
        now = self._clock()

        if cookie_token:
            rec = self._sessions.get(cookie_token)
            if rec is not None:
                if self._is_expired(rec, now):
                    self._sessions.pop(cookie_token, None)
                elif hmac.compare_digest(rec.binding_key, binding_key):
                    rec.last_seen_mono = now
                    self._sessions.move_to_end(cookie_token)
                    return rec, False

        # Mint new server-owned session
        self.sweep_expired()

        # Enforce per-client cap by evicting oldest session for this client
        client_sids = self._client_session_ids(binding_key)
        while len(client_sids) >= self._max_per_client:
            oldest = client_sids.pop(0)
            self._sessions.pop(oldest, None)

        # Enforce global cap by evicting LRU session
        while len(self._sessions) >= self._max_active:
            self._sessions.popitem(last=False)

        sid = secrets.token_urlsafe(24)
        rec = SessionRecord(
            session_id=sid,
            binding_key=binding_key,
            created_mono=now,
            last_seen_mono=now,
            last_feature_mono=now,
        )
        self._sessions[sid] = rec
        return rec, True

    def is_budget_ok(self, rec: SessionRecord) -> bool:
        now = self._clock()
        if rec.terminated:
            return False
        if self._is_expired(rec, now):
            rec.terminated = True
            return False
        if rec.request_count >= self._max_requests:
            rec.terminated = True
            return False
        return True

    def record_observation(
        self,
        rec: SessionRecord,
        obs: RequestObservation,
        now_mono: float | None = None,
    ) -> list[str]:
        now = self._clock() if now_mono is None else now_mono
        elapsed = max(0.0, now - rec.last_feature_mono)
        apply_feature_decay(rec.features, elapsed, self._decay_half_life)
        rec.last_feature_mono = now

        if obs.route not in rec.routes:
            if len(rec.routes) < self._max_tracked_routes:
                rec.routes.add(obs.route)
            else:
                rec.route_overflow_count += 1
        rec.features["route_enumeration_rate"] = float(
            len(rec.routes) + rec.route_overflow_count
        )

        reasons: list[str] = []
        for signal, delta, reason in classify_observation(obs):
            rec.features[signal] = rec.features.get(signal, 0.0) + delta
            reasons.append(reason)
        return reasons
