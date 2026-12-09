import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.behavior_engine import BehaviorEngine  # noqa: E402
from antex_core.generate_enterprise_it import generate_enterprise_it  # noqa: E402
from antex_core.policy_engine import PolicyEngine  # noqa: E402
from antex_core.scenario_validate import validate_scenario_graph  # noqa: E402


class TestScenarioBehaviorPolicy(unittest.TestCase):
    def test_scenario_determinism_and_validation(self) -> None:
        schema = json.loads(
            (ROOT / "schemas" / "scenario-graph.v1.json").read_text(encoding="utf-8")
        )
        g1 = generate_enterprise_it(42)
        g2 = generate_enterprise_it(42)
        self.assertEqual(g1, g2)
        errs = [e for e in validate_scenario_graph(g1, schema) if not e.startswith("jsonschema")]
        self.assertEqual([], errs)

    def test_behavior_explainable_score(self) -> None:
        engine = BehaviorEngine(ROOT / "config" / "threat-scoring-rules.v1.json")
        result = engine.score({"route_enumeration_rate": 10.0})
        self.assertGreaterEqual(result["risk_score"], 25)
        self.assertTrue(result["contributions"])

    def test_policy_deterministic_decide(self) -> None:
        engine = PolicyEngine(ROOT / "config" / "engagement-policies.v1.json")
        d = engine.decide(75)
        self.assertEqual(d["action_profile"], "throttle")


if __name__ == "__main__":
    unittest.main()