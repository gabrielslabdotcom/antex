from __future__ import annotations

import time
from typing import Any, Callable


class CircuitOpenError(Exception):
    pass


class SimpleCircuitBreaker:
    def __init__(
        self,
        *,
        failure_threshold: int = 5,
        cooldown_seconds: float = 15.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = failure_threshold
        self._cooldown = cooldown_seconds
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None

    def allow(self) -> bool:
        if self._opened_at is None:
            return True
        if (self._clock() - self._opened_at) >= self._cooldown:
            # Half-open trial
            return True
        return False

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._threshold:
            self._opened_at = self._clock()


class InternalClient:
    """Bounded-timeout internal HTTP client with circuit breaker and no POST retries."""

    def __init__(self, internal_token: str) -> None:
        import httpx

        self._token = internal_token
        self._breaker = SimpleCircuitBreaker()
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=1.0, read=3.0, write=3.0, pool=1.0),
            limits=httpx.Limits(max_connections=64, max_keepalive_connections=16),
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def request_json(
        self,
        method: str,
        url: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self._breaker.allow():
            raise CircuitOpenError("internal circuit breaker open")
        headers = {"X-Antex-Internal-Token": self._token}
        try:
            resp = await self._client.request(method, url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            self._breaker.record_success()
            return data
        except Exception:
            self._breaker.record_failure()
            raise

    async def emit_event(self, url: str, event: dict[str, Any]) -> None:
        if not self._token:
            return
        headers = {
            "X-Antex-Internal-Token": self._token,
            "Content-Type": "application/json",
        }
        try:
            await self._client.post(url, json=event, headers=headers, timeout=1.5)
        except Exception:
            return
