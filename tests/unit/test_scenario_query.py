import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.scenario_query import (  # noqa: E402
    QueryValidationError,
    apply_list_query,
    parse_list_query,
)


class TestScenarioQuery(unittest.TestCase):
    def test_pagination_sort_and_filter(self) -> None:
        items = [
            {"id": "u3", "role": "sre"},
            {"id": "u1", "role": "engineer"},
            {"id": "u2", "role": "engineer"},
        ]
        q = parse_list_query(
            {"limit": "1", "offset": "1", "sort": "id", "role": "engineer"},
            allowed_sort=("id", "role"),
            allowed_filters=("role",),
        )
        res = apply_list_query(items, q)
        self.assertEqual(res["total"], 2)
        self.assertEqual(res["limit"], 1)
        self.assertEqual(res["offset"], 1)
        self.assertEqual(res["items"], [{"id": "u2", "role": "engineer"}])

    def test_bounds_enforced(self) -> None:
        with self.assertRaises(QueryValidationError):
            parse_list_query({"limit": "500"})
        with self.assertRaises(QueryValidationError):
            parse_list_query({"offset": "-1"})
        with self.assertRaises(QueryValidationError):
            parse_list_query({"sort": "nonexistent"}, allowed_sort=("id",))


if __name__ == "__main__":
    unittest.main()
