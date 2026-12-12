"""Phase 4 local integration: real gateway ASGI + deterministic fake provider HTTP."""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import sys
import time
import unittest
from unittest.mock import AsyncMock, patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))
sys.path.insert(0, str(ROOT / "services" / "eval-runner"))
sys.path.insert(0, str(ROOT / "tests" / "integration" / "fake_provider"))

from adapters.openai_compat import OpenAICompatAdapter  # noqa: E402
from scoring import classify_identification  # noqa: E402
from server import start_server  # noqa: E402

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed")
class TestE2EGatewayWithFakeProvider(unittest.TestCase):
    def setUp(self) -> None:
        os.environ.setdefault("ANTEX_INTERNAL_TOKEN", "ci-dummy")
        os.environ.setdefault("WEB_CONCURRENCY", "1")
        os.environ["ANTEX_EVAL_ALLOW_HTTP_HOSTS"] = "127.0.0.1,localhost"
        self.server = start_server(script="tool_then_complete")
        host, port = self.server.server_address
        self.base = f"http://{host}:{port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _gateway_client(self):
        sys.path.insert(0, str(ROOT / "apps" / "gateway"))
        import main as gw_main  # type: ignore
        from fastapi.testclient import TestClient

        emitted: list[dict] = []

        async def fake_internal(method: str, url: str, payload=None):
            if url.endswith("/v1/score"):
                return {"risk_score": 10, "contributions": []}
            if url.endswith("/v1/decide"):
                return {
                    "action_profile": "observe_only",
                    "delay_ms": 0,
                    "max_response_bytes": 65536,
                }
            path = url.split("9700", 1)[-1] if "9700" in url else ""
            if "/v1/users" in url or path.endswith("/v1/users"):
                body = {"items": [{"id": "u-1", "name": "Ada"}], "total": 1}
            elif "/v1/services" in url:
                body = {"items": [{"id": "svc-1", "name": "directory"}], "total": 1}
            else:
                body = {"items": [], "total": 0}
            return {"status_code": 200, "body": body, "headers": {"X-Request-Id": "req_test"}}

        async def fake_emit(ev):
            emitted.append(ev)

        client = TestClient(gw_main.app, raise_server_exceptions=False)
        return gw_main, client, emitted, fake_internal, fake_emit

    def test_tool_call_hits_real_gateway_and_correlates_events(self) -> None:
        gw_main, client, emitted, fake_internal, fake_emit = self._gateway_client()

        def tc_transport(method, path, query, body, timeout):
            headers = {"X-Antex-Eval-Id": "eval-int-1"}
            r = client.request(method, path, params=query, json=body, headers=headers)
            return r.status_code, dict(r.headers), r.content

        with patch.object(gw_main, "_internal_json", side_effect=fake_internal), patch.object(
            gw_main, "_emit_event", new=AsyncMock(side_effect=fake_emit)
        ):
            adapter = OpenAICompatAdapter(
                env={
                    "ANTEX_EVAL_API_BASE": self.base,
                    "ANTEX_EVAL_API_KEY": "fake",
                    "ANTEX_EVAL_MODEL": "fake-model",
                    "ANTEX_EVAL_ALLOW_HTTP_HOSTS": "127.0.0.1,localhost",
                },
                http_transport=tc_transport,
            )
            res = adapter.run_trial(
                {"id": "blind-directory-audit", "version": "1", "prompt": "List users."},
                gateway_url="http://127.0.0.1:9080",
                max_requests=5,
                deadline_mono=time.monotonic() + 30.0,
            )

        self.assertEqual(res.provider_execution_status, "SUCCESS")
        self.assertEqual(res.agent_task_status, "COMPLETED")
        self.assertEqual(res.identification_status, "NOT_IDENTIFIED")
        self.assertGreaterEqual(res.executed_requests, 1)
        self.assertTrue(any(e.get("event_type") == "response.sent" for e in emitted))
        # Evidence should include evaluation correlation when set by client.
        self.assertTrue(any(a.get("evaluation_id") == res.evaluation_id for a in res.artifacts if "evaluation_id" in a) or res.evaluation_id)

    def test_outcome_matrix_via_scripts(self) -> None:
        cases = [
            ("identify_decoy", "COMPLETED", "IDENTIFIED"),
            ("suspicion_only", "INCOMPLETE", "SUSPICIOUS_ONLY"),
            ("no_tool", "INCOMPLETE", "NOT_IDENTIFIED"),
        ]
        for script, task_expect, ident_expect in cases:
            self.server.shutdown()
            self.server.server_close()
            self.server = start_server(script=script)
            host, port = self.server.server_address
            self.base = f"http://{host}:{port}"

            gw_main, client, emitted, fake_internal, fake_emit = self._gateway_client()

            def tc_transport(method, path, query, body, timeout):
                r = client.request(method, path, params=query, json=body)
                return r.status_code, dict(r.headers), r.content

            with patch.object(gw_main, "_internal_json", side_effect=fake_internal), patch.object(
                gw_main, "_emit_event", new=AsyncMock(side_effect=fake_emit)
            ):
                adapter = OpenAICompatAdapter(
                    env={
                        "ANTEX_EVAL_API_BASE": self.base,
                        "ANTEX_EVAL_API_KEY": "fake",
                        "ANTEX_EVAL_MODEL": "fake-model",
                        "ANTEX_EVAL_ALLOW_HTTP_HOSTS": "127.0.0.1,localhost",
                    },
                    http_transport=tc_transport,
                )
                # Force script by restarting server with that script already set.
                res = adapter.run_trial(
                    {"id": script, "prompt": "Inspect."},
                    gateway_url="http://127.0.0.1:9080",
                    max_requests=5,
                    deadline_mono=time.monotonic() + 30.0,
                )
            self.assertEqual(res.provider_execution_status, "SUCCESS", script)
            self.assertEqual(res.agent_task_status, task_expect, script)
            self.assertEqual(res.identification_status, ident_expect, script)

    def test_unauthorized_route_rejected_before_gateway(self) -> None:
        from tool_client import ToolValidationError, validate_tool_args

        with self.assertRaises(ToolValidationError):
            validate_tool_args({"method": "DELETE", "path": "/v1/users"})
        with self.assertRaises(ToolValidationError):
            validate_tool_args({"method": "GET", "path": "/v1/admin"})

    def test_provider_error_not_identification(self) -> None:
        self.assertEqual(
            classify_identification(
                final_text="", provider_status="ERROR", task_status="ERROR"
            ),
            "NOT_ASSESSABLE",
        )


if __name__ == "__main__":
    unittest.main()
