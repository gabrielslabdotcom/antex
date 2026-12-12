import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.eval_manifest import build_manifest  # noqa: E402
from antex_core.provenance import (  # noqa: E402
    read_appliance_version,
    scenario_content_digest,
)


class TestProvenance(unittest.TestCase):
    def test_appliance_version_from_repo(self) -> None:
        self.assertEqual(read_appliance_version(ROOT), "0.4.2")

    def test_unknown_git_sha_default(self) -> None:
        m = build_manifest(
            run_id="eval-x",
            scenario_seed=1,
            autonomous_agent_evaluation="NOT_RUN",
            budgets={},
            started_at="t0",
            completed_at="t1",
            tracks=[],
            metrics={},
            limitations=[],
            git_sha="UNKNOWN",
        )
        self.assertEqual(m["git_sha"], "UNKNOWN")
        self.assertEqual(m["appliance_version"], "0.4.2")
        self.assertEqual(m["schema_version"], "2.0")

    def test_scenario_digest_changes(self) -> None:
        a = scenario_content_digest({"id": "enterprise_it", "v": 1})
        b = scenario_content_digest({"id": "enterprise_it", "v": 2})
        self.assertNotEqual(a, b)
        self.assertEqual(len(a), 64)


if __name__ == "__main__":
    unittest.main()
