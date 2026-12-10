import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.generate_enterprise_it import generate_enterprise_it  # noqa: E402
from antex_core.scenario_validate import validate_graph_semantics  # noqa: E402


class TestEnterpriseItGraph(unittest.TestCase):
    def test_seed42_matches_snapshot_and_is_deterministic(self) -> None:
        g1 = generate_enterprise_it(42)
        g2 = generate_enterprise_it(42)
        self.assertEqual(g1, g2)
        fixture = json.loads(
            (ROOT / "tests" / "fixtures" / "enterprise-it-seed42-graph.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(g1, fixture)

    def test_referential_integrity_and_reserved_domains(self) -> None:
        g = generate_enterprise_it(42)
        self.assertEqual(validate_graph_semantics(g), [])
        serialized = json.dumps(g)
        self.assertNotIn("SynthCorp", serialized)
        self.assertNotIn("Alice Synth", serialized)
        for ent in g["entities"]:
            email = ent.get("attributes", {}).get("email")
            if email:
                self.assertTrue(email.endswith(".invalid"), f"Non-reserved email: {email}")


if __name__ == "__main__":
    unittest.main()
