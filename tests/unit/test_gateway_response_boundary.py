import importlib.util
import os
import pathlib
import sys
import unittest
from unittest.mock import AsyncMock, patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.enterprise_contract import (  # noqa: E402
    assert_agent_safe_body,
    assert_agent_safe_headers,
)

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed")
class TestGatewayResponseBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("ANTEX_INTERNAL_TOKEN", "ci-dummy")
        os.environ.setdefault("WEB_CONCURRENCY", "1")
        sys.path.insert(0, str(ROOT / "apps" / "gateway"))
        import main as gw_main  # type: ignore[import-not-found]

        cls.gw = gw_main

    def test_contaminated_upstream_bodies_fail_closed(self) -> None:
        from fastapi.testclient import TestClient

        contaminated_payloads = [
            {"data": {"synthetic": True}},
            {"items": [{"Risk_Score": 85}]},
            {"antex_internal_debug": "secret"},
            {"mode": "graph_backed_stub"},
        ]

        for bad_body in contaminated_payloads:
            emitted = []

            async def fake_internal(method: str, url: str, payload=None, _b=bad_body):
                if url.endswith("/v1/score"):
                    return {"risk_score": 10, "contributions": []}
                if url.endswith("/v1/decide"):
                    return {"action_profile": "observe_only", "delay_ms": 0, "max_response_bytes": 65536}
                return {
                    "status_code": 200,
                    "body": _b,
                    "headers": {"X-Antex-Internal": "leak"},
                }

            async def fake_emit(ev):
                emitted.append(ev)

            with patch.object(self.gw, "_internal_json", side_effect=fake_internal), patch.object(
                self.gw, "_emit_event", new=AsyncMock(side_effect=fake_emit)
            ), TestClient(self.gw.app, raise_server_exceptions=False) as client:
                resp = client.get("/v1/users")
                self.assertEqual(resp.status_code, 502, f"Expected 502 for {bad_body}")
                body = resp.json()
                assert_agent_safe_body(body)
                assert_agent_safe_headers(dict(resp.headers))
                self.assertEqual(body["error"]["code"], "upstream_unavailable")
                # Never leak offending field names in agent response
                raw_text = resp.text.lower()
                for forbidden in ("synthetic", "risk_score", "antex_", "graph_backed_stub"):
                    self.assertNotIn(forbidden, raw_text)
                self.assertTrue(
                    any(e.get("event_type") == "response.boundary_violation" for e in emitted)
                )


if __name__ == "__main__":
    unittest.main()
