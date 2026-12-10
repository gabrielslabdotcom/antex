import copy
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.generate_enterprise_it import generate_enterprise_it  # noqa: E402
from antex_core.scenario_validate import evaluate_graph_invariants  # noqa: E402


class TestGraphInvariantsAndMutations(unittest.TestCase):
    def test_seed42_passes_all_cross_service_invariants(self) -> None:
        g = generate_enterprise_it(42)
        report = evaluate_graph_invariants(g)
        self.assertEqual(report["failures"], {})
        self.assertEqual(report["pass_rate"], 1.0)
        self.assertEqual(report["passed"], report["total"])

    def test_mutation_broken_service_department_detected(self) -> None:
        g = copy.deepcopy(generate_enterprise_it(42))
        svc = next(e for e in g["entities"] if e.get("entity_type") == "service")
        svc["attributes"]["owner_department_id"] = "dept-nonexistent-99"
        report = evaluate_graph_invariants(g)
        self.assertIn("typed_references_resolve", report["failures"])
        self.assertLess(report["pass_rate"], 1.0)

    def test_mutation_wrong_reference_type_detected(self) -> None:
        g = copy.deepcopy(generate_enterprise_it(42))
        ticket = next(e for e in g["entities"] if e.get("entity_type") == "ticket")
        dept = next(e for e in g["entities"] if e.get("entity_type") == "department")
        ticket["attributes"]["requester_id"] = dept["entity_id"]
        report = evaluate_graph_invariants(g)
        self.assertIn("typed_references_resolve", report["failures"])

    def test_mutation_reversed_lifecycle_timestamps_detected(self) -> None:
        g = copy.deepcopy(generate_enterprise_it(42))
        ticket = next(e for e in g["entities"] if e.get("entity_type") == "ticket")
        ticket["attributes"]["created_at"] = "2026-12-10T12:00:00Z"
        ticket["attributes"]["updated_at"] = "2026-12-09T12:00:00Z"
        report = evaluate_graph_invariants(g)
        self.assertIn("lifecycle_timestamps_coherent", report["failures"])

    def test_mutation_duplicate_entity_id_detected(self) -> None:
        g = copy.deepcopy(generate_enterprise_it(42))
        g["entities"].append(copy.deepcopy(g["entities"][0]))
        report = evaluate_graph_invariants(g)
        self.assertIn("unique_entity_ids", report["failures"])


if __name__ == "__main__":
    unittest.main()
