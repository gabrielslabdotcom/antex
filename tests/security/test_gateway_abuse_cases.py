import asyncio
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))
sys.path.insert(0, str(ROOT / "apps" / "gateway"))

from antex_core.gateway_safety import BoundedRateLimiter, client_binding_key  # noqa: E402
from antex_core.observable_features import RequestObservation  # noqa: E402
from ingress import BodyReadTimeoutError, PayloadTooLargeError, read_stream_bounded  # noqa: E402
from internal_client import SimpleCircuitBreaker  # noqa: E402
from session_store import BoundedSessionStore  # noqa: E402


class TestGatewayAbuseCases(unittest.TestCase):
    def test_ac01_streaming_body_aborts_before_full_buffering(self) -> None:
        chunks_yielded = 0

        async def huge_stream():
            nonlocal chunks_yielded
            for _ in range(100):
                chunks_yielded += 1
                yield b"A" * 512

        async def run():
            with self.assertRaises(PayloadTooLargeError):
                await read_stream_bounded(
                    huge_stream(),
                    max_bytes=1024,
                    chunk_timeout=1.0,
                    total_timeout=2.0,
                )

        asyncio.run(run())
        # Must abort on 3rd chunk (1536 > 1024), never reading all 100 chunks
        self.assertEqual(chunks_yielded, 3)

    def test_ac07_stalled_body_times_out(self) -> None:
        async def stalled_stream():
            yield b"partial"
            await asyncio.sleep(1.0)
            yield b"late"

        async def run():
            with self.assertRaises(BodyReadTimeoutError):
                await read_stream_bounded(
                    stalled_stream(),
                    max_bytes=1024,
                    chunk_timeout=0.05,
                    total_timeout=0.5,
                )

        asyncio.run(run())

    def test_ac04_route_cardinality_and_rate_map_bounded(self) -> None:
        store = BoundedSessionStore(
            max_active_sessions=10,
            max_sessions_per_client=5,
            max_session_seconds=600,
            max_requests_per_session=200,
            max_tracked_routes=5,
        )
        rec, _ = store.get_or_create(None, "client-a")
        for i in range(20):
            store.record_observation(
                rec,
                RequestObservation(method="GET", route=f"/v1/probe/{i}", status_code=404),
            )
        self.assertEqual(len(rec.routes), 5)
        self.assertEqual(rec.route_overflow_count, 15)
        self.assertEqual(rec.features["route_enumeration_rate"], 20.0)

        rl = BoundedRateLimiter(max_per_minute=10, max_keys=5)
        for i in range(50):
            rl.allow(f"198.51.100.{i}")
        self.assertEqual(rl.key_count(), 5)

    def test_ac10_session_hijack_and_expiry_reclamation(self) -> None:
        now = [1000.0]
        store = BoundedSessionStore(
            max_active_sessions=4,
            max_sessions_per_client=2,
            max_session_seconds=60,
            max_requests_per_session=5,
            max_tracked_routes=10,
            clock=lambda: now[0],
        )
        bind_a = client_binding_key("sec", "198.51.100.1", "ua-a")
        bind_b = client_binding_key("sec", "198.51.100.2", "ua-b")

        sess_a, created_a = store.get_or_create(None, bind_a)
        self.assertTrue(created_a)
        self.assertGreaterEqual(len(sess_a.session_id), 24)

        # Client B presenting Client A's cookie cannot resume Client A's session
        sess_b, created_b = store.get_or_create(sess_a.session_id, bind_b)
        self.assertTrue(created_b)
        self.assertNotEqual(sess_b.session_id, sess_a.session_id)

        # Client A presenting its own cookie resumes its session
        sess_a2, created_a2 = store.get_or_create(sess_a.session_id, bind_a)
        self.assertFalse(created_a2)
        self.assertEqual(sess_a2.session_id, sess_a.session_id)

        # Expiry reclamation using monotonic clock
        now[0] += 61.0
        swept = store.sweep_expired()
        self.assertEqual(swept, 2)
        self.assertEqual(len(store), 0)

    def test_circuit_breaker_opens_and_recovers(self) -> None:
        now = [50.0]
        cb = SimpleCircuitBreaker(failure_threshold=2, cooldown_seconds=10.0, clock=lambda: now[0])
        self.assertTrue(cb.allow())
        cb.record_failure()
        self.assertTrue(cb.allow())
        cb.record_failure()
        self.assertFalse(cb.allow())
        now[0] += 11.0
        self.assertTrue(cb.allow())
        cb.record_success()
        self.assertTrue(cb.allow())

    def test_gateway_main_uses_streaming_and_ignores_antex_session_header(self) -> None:
        src = (ROOT / "apps" / "gateway" / "main.py").read_text(encoding="utf-8")
        self.assertIn("read_stream_bounded", src)
        self.assertNotIn("await request.body()", src)
        self.assertNotIn('request.headers.get("X-Antex-Session-Id")', src)
        self.assertIn("assert_single_worker()", src)
        self.assertIn("concurrency_sem", src)


if __name__ == "__main__":
    unittest.main()
