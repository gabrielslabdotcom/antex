import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.behavior_test_harness import evaluate_observation_sequence  # noqa: E402
from antex_core.observable_features import RequestObservation  # noqa: E402


class TestBenignBehaviorCorpus(unittest.TestCase):
    def test_benign_profiles_stay_below_medium_risk_band(self) -> None:
        corpus = json.loads(
            (ROOT / "tests" / "fixtures" / "benign_behavior_corpus.json").read_text(
                encoding="utf-8"
            )
        )
        rules_path = ROOT / "config" / "threat-scoring-rules.v1.json"
        policies_path = ROOT / "config" / "engagement-policies.v1.json"

        for profile in corpus["profiles"]:
            obs_list = [RequestObservation(**item) for item in profile["observations"]]
            res = evaluate_observation_sequence(
                obs_list,
                rules_path=rules_path,
                policies_path=policies_path,
            )
            score = res["score"]["risk_score"]
            self.assertLess(
                score,
                35,
                f"Benign profile {profile['name']} exceeded low-risk band: score={score}",
            )
            self.assertEqual(res["score"]["confidence_label"], "low")


if __name__ == "__main__":
    unittest.main()
