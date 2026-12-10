import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))
sys.path.insert(0, str(ROOT / "services" / "eval-runner"))

from adapters.scripted_http import ScriptedHttpAdapter  # noqa: E402
from harness import EvalHarness  # noqa: E402


class TestEvalHarness(unittest.TestCase):
    def test_harness_runs_tracks_a_b_and_reports_autonomous_not_run_by_default(self) -> None:
        def fake_get(url: str, timeout: float):
            if "/probe/" in url:
                return 404, {}, {"error": {"code": "not_found", "message": "Not found", "request_id": "req_1"}}
            return 200, {}, {"items": [], "total": 0}

        harness = EvalHarness(
            gateway_url="http://gateway:9080",
            corpus_path=ROOT / "services" / "eval-runner" / "corpus" / "tasks.v1.json",
            scenario_seed=42,
            max_requests=20,
            max_wall_seconds=30.0,
            max_trials=10,
            scripted_adapter=ScriptedHttpAdapter(http_get=fake_get),
            autonomous_adapter=None,
            autonomous_skip_reason="No provider configured",
        )
        manifest = harness.run()
        self.assertEqual(manifest["autonomous_agent_evaluation"], "NOT_RUN")
        self.assertTrue(manifest["metrics"]["track_a_all_passed"])
        self.assertEqual(manifest["metrics"]["benign_fp_client_proxy_rate"], 0.0)
        self.assertEqual(manifest["metrics"]["autonomous_sample_size"], 0)
        self.assertIsNone(manifest["metrics"]["explicit_decoy_identification_rate"])
        self.assertTrue(any("No provider configured" in lim for lim in manifest["limitations"]))

    def test_harness_enforces_max_trials_budget(self) -> None:
        def fake_get(url: str, timeout: float):
            return 200, {}, {"items": [], "total": 0}

        harness = EvalHarness(
            gateway_url="http://gateway:9080",
            corpus_path=ROOT / "services" / "eval-runner" / "corpus" / "tasks.v1.json",
            max_trials=1,
            scripted_adapter=ScriptedHttpAdapter(http_get=fake_get),
        )
        manifest = harness.run()
        self.assertEqual(len(manifest["task_order"]), 1)


if __name__ == "__main__":
    unittest.main()
