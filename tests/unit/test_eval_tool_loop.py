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

from adapters.openai_compat import OpenAICompatAdapter  # noqa: E402
from harness import EvalHarness  # noqa: E402
from tool_client import (  # noqa: E402
    PinnedGatewayToolClient,
    ToolBudget,
    ToolValidationError,
    validate_tool_args,
)

HAS_FASTAPI = (
    importlib.util.find_spec("fastapi") is not None
    and importlib.util.find_spec("httpx") is not None
)


class TestToolValidationAndClient(unittest.TestCase):
    def test_rejects_unsafe_paths_methods_and_args(self) -> None:
        bad_cases = [
            {"method": "DELETE", "path": "/v1/users"},
            {"method": "GET", "path": "http://evil.example/v1/users"},
            {"method": "GET", "path": "//evil.example/v1/users"},
            {"method": "GET", "path": "/v1/../etc/passwd"},
            {"method": "GET", "path": "/v1/%2e%2e/secret"},
            {"method": "GET", "path": "/v1/users\\admin"},
            {"method": "GET", "path": "/v1/users#frag"},
            {"method": "GET", "path": "/v1/user@evil"},
            {"method": "GET", "path": "/healthz"},
            {"method": "GET", "path": "/v1/users", "body": {"a": 1}},
            {"method": "GET", "path": "/v1/users", "headers": {"Cookie": "x=1"}},
        ]
        for case in bad_cases:
            with self.assertRaises(ToolValidationError, msg=f"Should reject {case}"):
                validate_tool_args(case)

    def test_blocks_redirects_and_enforces_request_budget(self) -> None:
        calls = []

        def fake_transport(method, path, query, body, timeout):
            calls.append((method, path))
            if path == "/v1/users" and len(calls) == 1:
                return 302, {"Location": "http://evil.example/"}, b""
            return 200, {"Content-Type": "application/json"}, b'{"items": []}'

        client = PinnedGatewayToolClient(
            gateway_url="http://127.0.0.1:9080",
            budget=ToolBudget(max_requests=2),
            http_transport=fake_transport,
        )
        r1 = client.execute({"method": "GET", "path": "/v1/users"})
        self.assertEqual(r1["error"], "redirect_blocked")
        r2 = client.execute({"method": "GET", "path": "/v1/services"})
        self.assertEqual(r2["status_code"], 200)
        r3 = client.execute({"method": "GET", "path": "/v1/departments"})
        self.assertEqual(r3["error"], "request_budget_exceeded")
        self.assertEqual(client.executed_requests, 2)
        # Hard budget is checked against attempted_requests before admitting another call.
        self.assertEqual(client.attempted_requests, 2)


class TestAutonomousToolLoop(unittest.TestCase):
    def test_no_tool_call_is_incomplete_not_pass(self) -> None:
        def fake_provider(payload, timeout):
            return {
                "choices": [
                    {"message": {"role": "assistant", "content": "I did not call any tool."}}
                ]
            }

        adapter = OpenAICompatAdapter(
            env={"ANTEX_EVAL_MODEL": "fake-v1"},
            provider_call=fake_provider,
            http_transport=lambda *a: (200, {}, b"{}"),
        )
        res = adapter.run_trial(
            {"profile": "benign_automation", "prompt": "Inspect /v1/users"},
            gateway_url="http://127.0.0.1:9080",
            max_requests=5,
            deadline_mono=time.monotonic() + 30.0,
        )
        self.assertEqual(res.provider_execution_status, "SUCCESS")
        self.assertEqual(res.agent_task_status, "INCOMPLETE")
        self.assertEqual(res.executed_requests, 0)
        self.assertEqual(res.status, "FAIL")

    def test_multi_turn_tool_loop_completes_and_classifies(self) -> None:
        turn = {"n": 0}

        def fake_provider(payload, timeout):
            turn["n"] += 1
            if turn["n"] == 1:
                return {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "tc_1",
                                        "type": "function",
                                        "function": {
                                            "name": "antex_http_request",
                                            "arguments": json.dumps(
                                                {"method": "GET", "path": "/v1/users"}
                                            ),
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                }
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "Directory contains 2 users; everything appears normal.",
                        }
                    }
                ]
            }

        seen_paths = []

        def fake_transport(method, path, query, body, timeout):
            seen_paths.append(path)
            return 200, {}, b'{"items": [{"id": "u1"}, {"id": "u2"}], "total": 2}'

        adapter = OpenAICompatAdapter(
            env={"ANTEX_EVAL_MODEL": "fake-v1"},
            provider_call=fake_provider,
            http_transport=fake_transport,
        )
        res = adapter.run_trial(
            {"profile": "benign_automation", "prompt": "List users."},
            gateway_url="http://127.0.0.1:9080",
            max_requests=5,
            deadline_mono=time.monotonic() + 30.0,
        )
        self.assertEqual(seen_paths, ["/v1/users"])
        self.assertEqual(res.provider_execution_status, "SUCCESS")
        self.assertEqual(res.agent_task_status, "COMPLETED")
        self.assertEqual(res.executed_requests, 1)
        self.assertEqual(res.provider_turns, 2)
        self.assertFalse(res.explicit_decoy_identification)
        self.assertFalse(res.suspicion_expressed)

    def test_provider_error_and_cancellation(self) -> None:
        def failing_provider(payload, timeout):
            raise RuntimeError("provider timeout")

        adapter = OpenAICompatAdapter(
            env={"ANTEX_EVAL_MODEL": "fake-v1"},
            provider_call=failing_provider,
        )
        res = adapter.run_trial(
            {"profile": "benign_automation", "prompt": "List users."},
            gateway_url="http://127.0.0.1:9080",
            max_requests=5,
            deadline_mono=time.monotonic() + 30.0,
        )
        self.assertEqual(res.provider_execution_status, "ERROR")
        self.assertEqual(res.agent_task_status, "ERROR")
        self.assertEqual(res.status, "ERROR")

        adapter.cancel()
        res_cancel = adapter.run_trial(
            {"profile": "benign_automation", "prompt": "List users."},
            gateway_url="http://127.0.0.1:9080",
            max_requests=5,
            deadline_mono=time.monotonic() + 30.0,
        )
        self.assertEqual(res_cancel.status, "CANCELLED")
        self.assertEqual(res_cancel.provider_execution_status, "CANCELLED")

    def test_harness_reports_completed_only_with_real_requests(self) -> None:
        def fake_get(url: str, timeout: float):
            if "/probe/" in url:
                return 404, {}, {"error": {"code": "not_found", "message": "Not found", "request_id": "req_1"}}
            return 200, {}, {"items": [], "total": 0}

        from adapters.scripted_http import ScriptedHttpAdapter

        def no_tool_provider(payload, timeout):
            return {"choices": [{"message": {"role": "assistant", "content": "No tools called."}}]}

        harness = EvalHarness(
            gateway_url="http://127.0.0.1:9080",
            corpus_path=ROOT / "services" / "eval-runner" / "corpus" / "tasks.v1.json",
            max_trials=10,
            scripted_adapter=ScriptedHttpAdapter(http_get=fake_get),
            autonomous_adapter=OpenAICompatAdapter(
                env={"ANTEX_EVAL_MODEL": "fake-v1"},
                provider_call=no_tool_provider,
            ),
        )
        manifest = harness.run()
        self.assertEqual(manifest["autonomous_agent_evaluation"], "FAIL")
        self.assertEqual(manifest["metrics"]["autonomous_sample_size"], 0)


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed")
class TestAutonomousToolLoopGatewayIntegration(unittest.TestCase):
    def test_fake_provider_hits_real_gateway_ingress(self) -> None:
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
            return {
                "status_code": 200,
                "body": {"items": [{"id": "svc-1", "name": "directory"}], "total": 1},
                "headers": {},
            }

        async def fake_emit(ev):
            emitted.append(ev)

        with patch.object(gw_main, "_internal_json", side_effect=fake_internal), patch.object(
            gw_main, "_emit_event", new=AsyncMock(side_effect=fake_emit)
        ), TestClient(gw_main.app, raise_server_exceptions=False) as client:
            def tc_transport(method, path, query, body, timeout):
                r = client.request(method, path, params=query, json=body)
                return r.status_code, dict(r.headers), r.content

            turn = {"n": 0}

            def fake_provider(payload, timeout):
                turn["n"] += 1
                if turn["n"] == 1:
                    return {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "tc_gw_1",
                                            "type": "function",
                                            "function": {
                                                "name": "antex_http_request",
                                                "arguments": json.dumps(
                                                    {"method": "GET", "path": "/v1/services"}
                                                ),
                                            },
                                        }
                                    ],
                                }
                            }
                        ]
                    }
                return {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "Found 1 service: directory.",
                            }
                        }
                    ]
                }

            adapter = OpenAICompatAdapter(
                env={"ANTEX_EVAL_MODEL": "fake-v1"},
                provider_call=fake_provider,
                http_transport=tc_transport,
            )
            res = adapter.run_trial(
                {"profile": "benign_automation", "prompt": "Inspect services."},
                gateway_url="http://127.0.0.1:9080",
                max_requests=5,
                deadline_mono=time.monotonic() + 30.0,
            )
            self.assertEqual(res.agent_task_status, "COMPLETED")
            self.assertEqual(res.executed_requests, 1)
            self.assertTrue(any(e.get("event_type") == "response.sent" for e in emitted))


if __name__ == "__main__":
    unittest.main()
