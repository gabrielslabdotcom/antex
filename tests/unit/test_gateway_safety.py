import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.gateway_safety import (  # noqa: E402
    BoundedLRUMap,
    BoundedRateLimiter,
    assert_single_worker,
    client_binding_key,
    load_gateway_budget,
    parse_trusted_proxies,
    resolve_client_ip,
)


class TestGatewaySafety(unittest.TestCase):
    def test_load_gateway_budget_defaults_and_bounds(self) -> None:
        b = load_gateway_budget({})
        self.assertEqual(b.max_body_bytes, 65536)
        self.assertEqual(b.max_active_sessions, 1000)
        self.assertEqual(b.max_concurrent_requests, 64)

        with self.assertRaises(ValueError):
            load_gateway_budget({"ANTEX_MAX_BODY_BYTES": "0"})
        with self.assertRaises(ValueError):
            load_gateway_budget({"ANTEX_MAX_SESSION_SECONDS": "999999"})
        with self.assertRaises(ValueError):
            load_gateway_budget({"ANTEX_MAX_ACTIVE_SESSIONS": "not-an-int"})

    def test_single_worker_guard(self) -> None:
        assert_single_worker({})
        assert_single_worker({"WEB_CONCURRENCY": "1", "UVICORN_WORKERS": "1"})
        with self.assertRaises(RuntimeError):
            assert_single_worker({"WEB_CONCURRENCY": "2"})
        with self.assertRaises(RuntimeError):
            assert_single_worker({"UVICORN_WORKERS": "4"})

    def test_trusted_proxy_ip_resolution(self) -> None:
        # Empty trusted list ignores spoofed X-Forwarded-For
        ip = resolve_client_ip("198.51.100.20", {"X-Forwarded-For": "203.0.113.9"}, ())
        self.assertEqual(ip, "198.51.100.20")

        # Trusted proxy uses rightmost untrusted hop
        trusted = parse_trusted_proxies("10.0.0.0/8, 172.16.0.0/12")
        ip2 = resolve_client_ip(
            "10.0.0.5",
            {"X-Forwarded-For": "198.51.100.1, 203.0.113.7, 10.0.0.2"},
            trusted,
        )
        self.assertEqual(ip2, "203.0.113.7")

    def test_bounded_lru_and_rate_limiter(self) -> None:
        lru: BoundedLRUMap[str, int] = BoundedLRUMap(2)
        lru.set("a", 1)
        lru.set("b", 2)
        lru.set("c", 3)
        self.assertEqual(len(lru), 2)
        self.assertIsNone(lru.get("a"))
        self.assertEqual(lru.get("b"), 2)

        now = [100.0]
        rl = BoundedRateLimiter(max_per_minute=2, max_keys=10, clock=lambda: now[0])
        self.assertTrue(rl.allow("k1"))
        self.assertTrue(rl.allow("k1"))
        self.assertFalse(rl.allow("k1"))
        now[0] += 61.0
        self.assertTrue(rl.allow("k1"))

    def test_client_binding_key_differs_across_clients(self) -> None:
        k1 = client_binding_key("secret", "198.51.100.1", "agent-a")
        k2 = client_binding_key("secret", "198.51.100.2", "agent-a")
        self.assertNotEqual(k1, k2)


if __name__ == "__main__":
    unittest.main()
