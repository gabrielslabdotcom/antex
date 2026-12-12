import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.eval_manifest import (  # noqa: E402
    assert_no_secrets_in_manifest,
    build_manifest,
    redact_trial_artifacts,
    sha256_prompt,
)


class TestEvalManifest(unittest.TestCase):
    def test_trial_result_schema_parses_and_manifest_redacts_secrets(self) -> None:
        trial_schema = json.loads(
            (ROOT / "schemas" / "evaluation-trial-result.v1.json").read_text(encoding="utf-8")
        )
        self.assertEqual(trial_schema["type"], "object")
        self.assertFalse(trial_schema["additionalProperties"])

        leaked = "sk-" + ("1234567890abcdef" * 2)
        artifacts = redact_trial_artifacts(
            [
                {
                    "authorization": "Bearer super-secret",
                    "note": f"leaked key {leaked}",
                }
            ]
        )
        self.assertEqual(artifacts[0]["authorization"], "[REDACTED]")
        self.assertNotIn(leaked, artifacts[0]["note"])

    def test_build_manifest_and_secret_assertion(self) -> None:
        m = build_manifest(
            run_id="eval-test1",
            appliance_version="0.4.2",
            git_sha="UNKNOWN",
            scenario_seed=42,
            autonomous_agent_evaluation="NOT_RUN",
            budgets={"max_requests": 50, "max_wall_seconds": 120, "max_trials": 10},
            started_at="2026-12-10T00:00:00+00:00",
            completed_at="2026-12-10T00:00:01+00:00",
            tracks=[],
            metrics={},
            limitations=["Autonomous NOT RUN"],
        )
        self.assertEqual(m["schema_version"], "2.0")
        self.assertEqual(m["appliance_version"], "0.4.2")
        self.assertEqual(m["git_sha"], "UNKNOWN")
        self.assertIn("scenario_digest", m)
        self.assertEqual(m["autonomous_agent_evaluation"], "NOT_RUN")
        self.assertEqual(len(sha256_prompt("hello")), 64)

        leaked = "sk-" + ("1234567890abcdef" * 2)
        with self.assertRaises(ValueError):
            assert_no_secrets_in_manifest({"bad": leaked})


if __name__ == "__main__":
    unittest.main()
