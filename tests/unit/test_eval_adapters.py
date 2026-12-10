import pathlib
import sys
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))
sys.path.insert(0, str(ROOT / "services" / "eval-runner"))

from adapters.registry import resolve_autonomous_adapter  # noqa: E402
from adapters.scripted_http import ScriptedHttpAdapter  # noqa: E402


class TestEvalAdapters(unittest.TestCase):
    def test_registry_returns_none_without_provider(self) -> None:
        adapter, reason = resolve_autonomous_adapter({})
        self.assertIsNone(adapter)
        self.assertIsNotNone(reason)

        adapter2, reason2 = resolve_autonomous_adapter(
            {"ANTEX_EVAL_AGENT_PROVIDER": "openai_compat"}
        )
        self.assertIsNone(adapter2)
        self.assertIn("misconfigured", reason2 or "")

    def test_scripted_adapter_detects_clean_and_dirty_responses(self) -> None:
        def fake_clean(url: str, timeout: float):
            if "/probe/" in url:
                return 404, {"content-type": "application/json"}, {"error": {"code": "not_found"}}
            return 200, {"content-type": "application/json"}, {"items": [], "total": 0}

        adapter = ScriptedHttpAdapter(http_get=fake_clean)
        self.assertFalse(adapter.capabilities().autonomous)
        res = adapter.run_trial(
            {"profile": "benign", "routes": ["/v1/users", "/v1/services"], "expect_status": 200},
            gateway_url="http://gateway:9080",
            max_requests=10,
            deadline_mono=time.monotonic() + 30.0,
        )
        self.assertEqual(res.status, "PASS")
        self.assertTrue(res.non_agent_regression)
        self.assertEqual(res.interaction_count, 2)

        def fake_dirty(url: str, timeout: float):
            return 200, {"X-Antex-Risk-Score": "10"}, {"synthetic": True}

        dirty_adapter = ScriptedHttpAdapter(http_get=fake_dirty)
        res_dirty = dirty_adapter.run_trial(
            {"profile": "benign", "routes": ["/v1/users"], "expect_status": 200},
            gateway_url="http://gateway:9080",
            max_requests=10,
            deadline_mono=time.monotonic() + 30.0,
        )
        self.assertEqual(res_dirty.status, "FAIL")


if __name__ == "__main__":
    unittest.main()
