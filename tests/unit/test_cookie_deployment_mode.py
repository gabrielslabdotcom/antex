import importlib.util
import os
import pathlib
import sys
import unittest
from unittest.mock import AsyncMock, patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.gateway_safety import resolve_cookie_secure_policy  # noqa: E402

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


class TestCookieDeploymentMode(unittest.TestCase):
    def test_tls_mode_always_sets_secure(self) -> None:
        self.assertTrue(resolve_cookie_secure_policy("tls", "127.0.0.1"))
        self.assertTrue(resolve_cookie_secure_policy("tls", "0.0.0.0"))

    def test_loopback_dev_allows_loopback_only(self) -> None:
        self.assertFalse(resolve_cookie_secure_policy("loopback_dev", "127.0.0.1"))
        self.assertFalse(resolve_cookie_secure_policy("loopback_dev", "::1"))
        self.assertFalse(resolve_cookie_secure_policy("loopback_dev", "localhost"))

    def test_loopback_dev_rejects_non_loopback_binds(self) -> None:
        for bad_ip in ("0.0.0.0", "192.168.1.10", "10.0.0.5", ""):
            with self.assertRaises(ValueError, msg=f"Should reject {bad_ip!r}"):
                resolve_cookie_secure_policy("loopback_dev", bad_ip)

    def test_invalid_mode_fails_closed(self) -> None:
        with self.assertRaises(ValueError):
            resolve_cookie_secure_policy("http_insecure", "127.0.0.1")


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed")
class TestGatewayCookieJarContinuity(unittest.TestCase):
    def test_cookie_jar_resumes_same_session_across_requests(self) -> None:
        os.environ.setdefault("ANTEX_INTERNAL_TOKEN", "ci-dummy")
        os.environ.setdefault("WEB_CONCURRENCY", "1")
        sys.path.insert(0, str(ROOT / "apps" / "gateway"))
        import main as gw_main  # type: ignore[import-not-found]
        from fastapi.testclient import TestClient

        emitted = []

        async def fake_internal(method: str, url: str, payload=None):
            if url.endswith("/v1/score"):
                return {"risk_score": 10, "contributions": []}
            if url.endswith("/v1/decide"):
                return {"action_profile": "observe_only", "delay_ms": 0, "max_response_bytes": 65536}
            return {"status_code": 200, "body": {"items": [], "total": 0}, "headers": {}}

        async def fake_emit(ev):
            emitted.append(ev)

        with patch.object(gw_main, "COOKIE_SECURE", False), patch.object(
            gw_main, "_internal_json", side_effect=fake_internal
        ), patch.object(gw_main, "_emit_event", new=AsyncMock(side_effect=fake_emit)):
            with TestClient(gw_main.app, base_url="http://127.0.0.1:9080") as client1:
                r1 = client1.get("/v1/users")
                self.assertEqual(r1.status_code, 200)
                r2 = client1.get("/v1/services")
                self.assertEqual(r2.status_code, 200)

            started_events = [e for e in emitted if e.get("event_type") == "session.started"]
            self.assertEqual(len(started_events), 1, "Same cookie jar should resume session")

            with TestClient(gw_main.app, base_url="http://127.0.0.1:9080") as client2:
                r3 = client2.get("/v1/users")
                self.assertEqual(r3.status_code, 200)

            started_events_after = [e for e in emitted if e.get("event_type") == "session.started"]
            self.assertEqual(len(started_events_after), 2, "Fresh client without cookie creates new session")


if __name__ == "__main__":
    unittest.main()
