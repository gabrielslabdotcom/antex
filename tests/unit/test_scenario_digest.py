import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.provenance import scenario_content_digest  # noqa: E402


class TestScenarioDigest(unittest.TestCase):
    def test_corpus_digest_stable(self) -> None:
        corpus = json.loads(
            (ROOT / "services/eval-runner/corpus/tasks.v1.json").read_text(encoding="utf-8")
        )
        d1 = scenario_content_digest(corpus)
        d2 = scenario_content_digest(corpus)
        self.assertEqual(d1, d2)

    def test_key_order_irrelevant(self) -> None:
        self.assertEqual(
            scenario_content_digest({"b": 1, "a": 2}),
            scenario_content_digest({"a": 2, "b": 1}),
        )


if __name__ == "__main__":
    unittest.main()
