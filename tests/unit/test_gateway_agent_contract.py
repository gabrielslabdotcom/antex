import importlib.util
import os
import pathlib
import sys
import unittest
from unittest.mock import AsyncMock, patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


class TestGatewayStaticContract(unittest.TestCase):
    def test_gateway_source_removes_fingerprints_and_openapi(self) -> None:
        src = (ROOT / "apps" / "gateway" / "main.py").read_text(encoding="utf-8")
        self.assertIn("openapi_url=None", src)
        self.assertIn("docs_url=None", src)
        self.assertIn("redoc_url=None", src)
        self.assertNotIn("X-Antex-Risk-Score", src)
        self.assertNotIn('"synthetic": True', src)
        self.assertNotIn("kill_switch_active", src)
        self.assertNotIn("session_terminated_by_policy", src)
        self.assertNotIn("@app.get(\"/healthz\")", src)
        self.assertNotIn("@app.get(\"/readyz\")", src)
        self.assertNotIn("X-Antex-Simulate-Auth-Fail", src)
        self.assertNotIn("probe_schema", src)
        self.assertNotIn("behavior_test_harness", src)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed in local python3")
class TestGatewayAgentContractRuntime(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("ANTEX_INTERNAL_TOKEN", "ci-dummy")
        os.environ.setdefault("WEB_CONCURRENCY", "1")
        sys.path.insert(0, str(ROOT / "apps" / "gateway"))
        import main as gw_main  # type: ignore[import-not-found]

        cls.gw = gw_main

    def test_openapi_and_healthz_not_exposed(self) -> None:
        from fastapi.testclient import TestClient

        with TestClient(self.gw.app, raise_server_exceptions=False) as client:
            for path in ["/openapi.json", "/docs", "/redoc", "/healthz", "/readyz"]:
                resp = client.get(path)
                self.assertEqual(resp.status_code, 404, f"Expected 404 for {path}")
                self.assertIn("error", resp.json())

    def test_ingress_strips_internal_metadata_and_emits_events(self) -> None:
        from antex_core.enterprise_contract import (
            assert_agent_safe_body,
            assert_agent_safe_headers,
        )
        from fastapi.testclient import TestClient

        call_order = []

        async def fake_internal(method: str, url: str, payload=None):
            call_order.append(url)
            if url.endswith("/v1/score"):
                return {"risk_score": 15, "contributions": []}
            if url.endswith("/v1/decide"):
                return {"action_profile": "observe_only", "delay_ms": 0, "max_response_bytes": 65536}
            return {
                "status_code": 200,
                "body": {"items": [{"id": "user-alice-42"}], "total": 1},
                "headers": {},
                "internal_meta": {"scenario_id": "enterprise-it-42", "seed": 42, "route_matched": "/v1/users"},
            }

        emitted = []

        async def fake_emit(ev):
            emitted.append(ev)

        with patch.object(self.gw, "_internal_json", side_effect=fake_internal), patch.object(
            self.gw, "_emit_event", new=AsyncMock(side_effect=fake_emit)
        ), TestClient(self.gw.app, raise_server_exceptions=False) as client:
            resp = client.get("/v1/users")
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            assert_agent_safe_body(body)
            assert_agent_safe_headers(dict(resp.headers))
            self.assertEqual(body["total"], 1)
            self.assertIn("enterprise_sess=", resp.headers.get("set-cookie", ""))
            self.assertTrue(any(e.get("event_type") == "response.sent" for e in emitted))
            # Verify env handle runs before behavior scoring so post-env signals are observed
            self.assertEqual(len(call_order), 3)
            self.assertTrue(call_order[0].endswith("/v1/handle"))
            self.assertTrue(call_order[1].endswith("/v1/score"))
            self.assertTrue(call_order[2].endswith("/v1/decide"))

            # Verify unauthenticated POST /v1/tickets returns 401 standard error DTO
            unauth_resp = client.post("/v1/tickets", json={"title": "Test"})
            self.assertEqual(unauth_resp.status_code, 401)
            unauth_body = unauth_resp.json()
            assert_agent_safe_body(unauth_body)
            self.assertEqual(unauth_body["error"]["code"], "unauthorized")


if __name__ == "__main__":
    unittest.main()
