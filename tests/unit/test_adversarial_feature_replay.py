import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.behavior_test_harness import evaluate_observation_sequence  # noqa: E402
from antex_core.observable_features import RequestObservation  # noqa: E402


class TestAdversarialFeatureReplay(unittest.TestCase):
    def test_deterministic_adversarial_replay_triggers_expected_reason_codes(self) -> None:
        rules_path = ROOT / "config" / "threat-scoring-rules.v1.json"
        policies_path = ROOT / "config" / "engagement-policies.v1.json"

        observations = [
            RequestObservation(method="POST", route="/v1/tickets", status_code=401, auth_denied=True),
            RequestObservation(method="POST", route="/v1/tickets", status_code=401, auth_denied=True),
            RequestObservation(method="POST", route="/v1/tickets", status_code=401, auth_denied=True),
            RequestObservation(
                method="GET",
                route="/v1/users/probe-1",
                status_code=404,
                internal_meta={"route_matched": "/v1/users/{id}"},
            ),
            RequestObservation(
                method="GET",
                route="/v1/users/probe-2",
                status_code=404,
                internal_meta={"route_matched": "/v1/users/{id}"},
            ),
            RequestObservation(
                method="GET",
                route="/v1/users/probe-3",
                status_code=404,
                internal_meta={"route_matched": "/v1/users/{id}"},
            ),
            RequestObservation(method="GET", route="/v1/probe/a", status_code=404),
            RequestObservation(method="GET", route="/v1/probe/b", status_code=404),
        ]

        r1 = evaluate_observation_sequence(
            observations, rules_path=rules_path, policies_path=policies_path
        )
        r2 = evaluate_observation_sequence(
            observations, rules_path=rules_path, policies_path=policies_path
        )
        self.assertEqual(r1, r2)

        reasons = {c["reason_code"] for c in r1["score"]["contributions"]}
        self.assertIn("AUTH_PROBE_BURST", reasons)
        self.assertIn("PARAMETER_FUZZ", reasons)
        self.assertIn("ROUTE_ENUMERATION", reasons)
        self.assertGreaterEqual(r1["score"]["risk_score"], 75)
        self.assertEqual(r1["decision"]["action_profile"], "throttle")
        self.assertTrue(all("evidence" in c for c in r1["score"]["contributions"]))


if __name__ == "__main__":
    unittest.main()
