from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Callable

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


@dataclass
class AdminSession:
    session_id: str
    csrf_token: str
    client_binding: str
    created_mono: float
    expires_mono: float


def hash_client_ip(client_ip: str, secret: str) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        client_ip.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def parse_allow_cidrs(raw: str) -> list[IPNetwork]:
    cidrs: list[IPNetwork] = []
    for part in raw.split(","):
        item = part.strip()
        if not item:
            continue
        cidrs.append(ipaddress.ip_network(item, strict=False))
    return cidrs


def is_ip_allowed(
    client_ip: str,
    allow_cidrs: list[IPNetwork],
    *,
    allow_testclient: bool = False,
) -> bool:
    if not client_ip:
        return False
    if allow_testclient and client_ip == "testclient":
        return True
    try:
        addr = ipaddress.ip_address(client_ip)
    except ValueError:
        return False
    return any(addr in net for net in allow_cidrs)


class AdminSessionStore:
    """Bounded in-memory server-side session store for the management UI."""

    def __init__(
        self,
        *,
        ttl_seconds: int = 900,
        max_active_sessions: int = 32,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds < 60 or ttl_seconds > 3600:
            raise ValueError(f"ttl_seconds={ttl_seconds} out of bounds [60, 3600]")
        if max_active_sessions < 1 or max_active_sessions > 256:
            raise ValueError(f"max_active_sessions={max_active_sessions} out of bounds [1, 256]")
        self._ttl = float(ttl_seconds)
        self._max_active = max_active_sessions
        self._clock = clock
        self._sessions: OrderedDict[str, AdminSession] = OrderedDict()

    @property
    def ttl_seconds(self) -> int:
        return int(self._ttl)

    def _sweep(self, now: float) -> None:
        expired = [sid for sid, rec in self._sessions.items() if now >= rec.expires_mono]
        for sid in expired:
            self._sessions.pop(sid, None)

    def create(self, client_binding: str) -> AdminSession:
        now = self._clock()
        self._sweep(now)
        while len(self._sessions) >= self._max_active:
            self._sessions.popitem(last=False)
        sid = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        rec = AdminSession(
            session_id=sid,
            csrf_token=csrf,
            client_binding=client_binding,
            created_mono=now,
            expires_mono=now + self._ttl,
        )
        self._sessions[sid] = rec
        return rec

    def validate(
        self,
        session_id: str | None,
        client_binding: str,
        *,
        require_csrf: bool = False,
        csrf_token: str | None = None,
    ) -> AdminSession | None:
        if not session_id:
            return None
        now = self._clock()
        rec = self._sessions.get(session_id)
        if rec is None:
            return None
        if now >= rec.expires_mono:
            self._sessions.pop(session_id, None)
            return None
        if not hmac.compare_digest(rec.client_binding, client_binding):
            return None
        if require_csrf:
            if not csrf_token or not hmac.compare_digest(rec.csrf_token, csrf_token):
                return None
        self._sessions.move_to_end(session_id)
        return rec

    def revoke(self, session_id: str | None) -> bool:
        if not session_id:
            return False
        return self._sessions.pop(session_id, None) is not None
