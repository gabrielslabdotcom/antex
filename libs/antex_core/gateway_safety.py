from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Callable, Generic, Mapping, TypeVar

K = TypeVar("K")
V = TypeVar("V")

IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


@dataclass(frozen=True)
class GatewayBudget:
    max_body_bytes: int
    max_json_depth: int
    max_requests_per_minute: int
    max_response_bytes: int
    max_requests_per_session: int
    max_session_seconds: int
    max_cumulative_delay_ms: int
    max_active_sessions: int
    max_sessions_per_client: int
    max_tracked_routes: int
    max_rate_keys: int
    max_concurrent_requests: int
    body_read_timeout_seconds: float
    chunk_read_timeout_seconds: float


_INT_BOUNDS: dict[str, tuple[str, int, int, int]] = {
    "max_body_bytes": ("ANTEX_MAX_BODY_BYTES", 65536, 256, 1048576),
    "max_json_depth": ("ANTEX_MAX_JSON_DEPTH", 16, 1, 64),
    "max_requests_per_minute": ("ANTEX_MAX_REQUESTS_PER_MINUTE", 120, 1, 10000),
    "max_response_bytes": ("ANTEX_MAX_RESPONSE_BYTES", 65536, 256, 1048576),
    "max_requests_per_session": ("ANTEX_MAX_REQUESTS", 200, 1, 10000),
    "max_session_seconds": ("ANTEX_MAX_SESSION_SECONDS", 600, 1, 3600),
    "max_cumulative_delay_ms": ("ANTEX_MAX_CUMULATIVE_DELAY_MS", 15000, 0, 30000),
    "max_active_sessions": ("ANTEX_MAX_ACTIVE_SESSIONS", 1000, 1, 10000),
    "max_sessions_per_client": ("ANTEX_MAX_SESSIONS_PER_CLIENT", 10, 1, 100),
    "max_tracked_routes": ("ANTEX_MAX_TRACKED_ROUTES", 128, 1, 1024),
    "max_rate_keys": ("ANTEX_MAX_RATE_KEYS", 5000, 10, 50000),
    "max_concurrent_requests": ("ANTEX_MAX_CONCURRENT_REQUESTS", 64, 1, 1000),
}


def load_gateway_budget(env: Mapping[str, str] | None = None) -> GatewayBudget:
    src = env if env is not None else os.environ
    values: dict[str, Any] = {}
    for field_name, (env_key, default, lo, hi) in _INT_BOUNDS.items():
        raw = src.get(env_key, str(default)).strip()
        try:
            val = int(raw)
        except ValueError as exc:
            raise ValueError(f"{env_key} must be an integer, got {raw!r}") from exc
        if val < lo or val > hi:
            raise ValueError(f"{env_key}={val} out of allowed bounds [{lo}, {hi}]")
        values[field_name] = val

    for field_name, env_key, default, lo, hi in [
        ("body_read_timeout_seconds", "ANTEX_BODY_READ_TIMEOUT_SECONDS", 5.0, 0.1, 30.0),
        ("chunk_read_timeout_seconds", "ANTEX_CHUNK_READ_TIMEOUT_SECONDS", 2.0, 0.05, 15.0),
    ]:
        raw = src.get(env_key, str(default)).strip()
        try:
            fval = float(raw)
        except ValueError as exc:
            raise ValueError(f"{env_key} must be a float, got {raw!r}") from exc
        if fval < lo or fval > hi:
            raise ValueError(f"{env_key}={fval} out of allowed bounds [{lo}, {hi}]")
        values[field_name] = fval

    return GatewayBudget(**values)


def assert_single_worker(env: Mapping[str, str] | None = None) -> None:
    src = env if env is not None else os.environ
    for key in ("WEB_CONCURRENCY", "UVICORN_WORKERS"):
        raw = src.get(key)
        if raw is not None and raw.strip():
            try:
                workers = int(raw.strip())
            except ValueError as exc:
                raise RuntimeError(f"Invalid {key}={raw!r}; gateway requires single worker") from exc
            if workers != 1:
                raise RuntimeError(
                    f"Unsupported multi-worker configuration ({key}={workers}); "
                    "gateway in-memory session store requires workers=1"
                )


def parse_trusted_proxies(raw: str) -> tuple[IPNetwork, ...]:
    nets: list[IPNetwork] = []
    for item in raw.split(","):
        s = item.strip()
        if not s:
            continue
        nets.append(ipaddress.ip_network(s, strict=False))
    return tuple(nets)


def _ip_in_trusted(ip_str: str, trusted: tuple[IPNetwork, ...]) -> bool:
    if not trusted:
        return False
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return any(addr in net for net in trusted)


def resolve_client_ip(
    peer_ip: str | None,
    headers: Mapping[str, str],
    trusted_proxies: tuple[IPNetwork, ...] = (),
) -> str:
    peer = (peer_ip or "unknown").strip() or "unknown"
    if not trusted_proxies or not _ip_in_trusted(peer, trusted_proxies):
        return peer
    xff = headers.get("x-forwarded-for") or headers.get("X-Forwarded-For") or ""
    if not xff:
        return peer
    chain = [p.strip() for p in xff.split(",") if p.strip()]
    for candidate in reversed(chain):
        if not _ip_in_trusted(candidate, trusted_proxies):
            return candidate
    return chain[0] if chain else peer


def client_binding_key(secret: str, client_ip: str, user_agent: str = "") -> str:
    key = (secret or "antex-default-ephemeral-binding").encode("utf-8")
    msg = f"{client_ip}|{user_agent[:128]}".encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


class BoundedLRUMap(Generic[K, V]):
    def __init__(self, max_size: int) -> None:
        if max_size < 1:
            raise ValueError("max_size must be >= 1")
        self._max_size = max_size
        self._data: OrderedDict[K, V] = OrderedDict()

    def __len__(self) -> int:
        return len(self._data)

    def get(self, key: K, default: V | None = None) -> V | None:
        if key not in self._data:
            return default
        self._data.move_to_end(key)
        return self._data[key]

    def set(self, key: K, value: V) -> None:
        if key in self._data:
            self._data.move_to_end(key)
        self._data[key] = value
        while len(self._data) > self._max_size:
            self._data.popitem(last=False)

    def delete(self, key: K) -> None:
        self._data.pop(key, None)


class BoundedRateLimiter:
    """Monotonic-clock fixed-window rate limiter with bounded LRU key map."""

    def __init__(
        self,
        max_per_minute: int,
        max_keys: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_per_minute = max_per_minute
        self._buckets: BoundedLRUMap[str, tuple[int, float]] = BoundedLRUMap(max_keys)
        self._clock = clock

    def allow(self, key: str) -> bool:
        now = self._clock()
        entry = self._buckets.get(key)
        if entry is None or (now - entry[1]) >= 60.0:
            self._buckets.set(key, (1, now))
            return True
        count, window_start = entry
        if count + 1 > self._max_per_minute:
            return False
        self._buckets.set(key, (count + 1, window_start))
        return True

    def key_count(self) -> int:
        return len(self._buckets)


def is_loopback_bind(bind_ip: str) -> bool:
    raw = bind_ip.strip().lower()
    if raw == "localhost":
        return True
    try:
        return ipaddress.ip_address(raw).is_loopback
    except ValueError:
        return False


def resolve_cookie_secure_policy(deployment_mode: str, bind_ip: str) -> bool:
    """Resolve cookie Secure flag from explicit deployment mode and bind address.

    - "tls": Secure=True (default; requires TLS termination in front of listener).
    - "loopback_dev": Secure=False ONLY when bind_ip is loopback; fails closed
      with ValueError if paired with any non-loopback bind (e.g. 0.0.0.0).
    """
    mode = (deployment_mode or "tls").strip().lower()
    if mode == "tls":
        return True
    if mode == "loopback_dev":
        if not is_loopback_bind(bind_ip):
            raise ValueError(
                f"Unsafe deployment configuration: ANTEX_DEPLOYMENT_MODE=loopback_dev "
                f"is forbidden with non-loopback bind_ip={bind_ip!r}"
            )
        return False
    raise ValueError(
        f"Invalid ANTEX_DEPLOYMENT_MODE={deployment_mode!r}; expected 'tls' or 'loopback_dev'"
    )
