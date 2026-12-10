import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.policy_engine import ALLOWED_ACTION_PROFILES, PolicyEngine  # noqa: E402


class TestPolicyFailClosed(unittest.TestCase):
    def test_unknown_action_profile_fails_closed(self) -> None:
        bad_policies = [
            {
                "schema_version": "1.0",
                "policy_id": "p-bad",
                "name": "Bad Profile",
                "enabled": True,
                "action_profile": "invented_profile",
                "min_risk_score": 0,
                "max_risk_score": 100,
                "delay_ms": 0,
                "max_response_bytes": 65536,
                "fail_closed": True,
            }
        ]
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "policies.json"
            p.write_text(json.dumps(bad_policies), encoding="utf-8")
            engine = PolicyEngine(p)
            d = engine.decide(10)
            self.assertEqual(d["action_profile"], "safe_terminate")
            self.assertFalse(d["policy_matched"])
            self.assertTrue(d["fail_closed"])

    def test_unmatched_score_band_fails_closed(self) -> None:
        gap_policies = [
            {
                "schema_version": "1.0",
                "policy_id": "p-low",
                "name": "Low only",
                "enabled": True,
                "action_profile": "observe_only",
                "min_risk_score": 0,
                "max_risk_score": 20,
                "delay_ms": 0,
                "max_response_bytes": 65536,
                "fail_closed": True,
            }
        ]
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "policies.json"
            p.write_text(json.dumps(gap_policies), encoding="utf-8")
            engine = PolicyEngine(p)
            d = engine.decide(50)
            self.assertEqual(d["action_profile"], "safe_terminate")
            self.assertFalse(d["policy_matched"])
            self.assertIn(d["action_profile"], ALLOWED_ACTION_PROFILES)

    def test_out_of_range_score_fails_closed(self) -> None:
        engine = PolicyEngine(ROOT / "config" / "engagement-policies.v1.json")
        d = engine.decide(150)
        self.assertEqual(d["action_profile"], "safe_terminate")
        self.assertFalse(d["policy_matched"])


if __name__ == "__main__":
    unittest.main()
