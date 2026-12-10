import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.enterprise_contract import (  # noqa: E402
    ENTERPRISE_IT_ROUTES,
    assert_agent_safe_body,
    assert_agent_safe_headers,
    find_forbidden_headers,
    find_forbidden_keys,
    make_error,
)


class TestEnterpriseContract(unittest.TestCase):
    def test_error_dto_shape_and_schema_exists(self) -> None:
        schema_path = ROOT / "schemas" / "enterprise-error.v1.json"
        self.assertTrue(schema_path.is_file())
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["required"], ["error"])

        err = make_error("not_found", "The requested resource could not be found.")
        self.assertIn("error", err)
        self.assertEqual(err["error"]["code"], "not_found")
        self.assertTrue(err["error"]["request_id"].startswith("req_"))
        assert_agent_safe_body(err)

    def test_forbidden_key_and_value_scanner(self) -> None:
        bad = {
            "synthetic": True,
            "nested": {"risk_score": 10, "msg": "graph_backed_stub"},
            "antex_debug": "x",
        }
        hits = find_forbidden_keys(bad)
        self.assertTrue(any("synthetic" in h for h in hits))
        self.assertTrue(any("risk_score" in h for h in hits))
        self.assertTrue(any("graph_backed_stub" in h for h in hits))
        self.assertTrue(any("antex_debug" in h for h in hits))
        with self.assertRaises(AssertionError):
            assert_agent_safe_body(bad)

    def test_forbidden_header_scanner(self) -> None:
        bad_headers = {"Content-Type": "application/json", "X-Antex-Risk-Score": "42"}
        self.assertEqual(find_forbidden_headers(bad_headers), ["X-Antex-Risk-Score"])
        with self.assertRaises(AssertionError):
            assert_agent_safe_headers(bad_headers)
        assert_agent_safe_headers({"Content-Type": "application/json", "Allow": "GET"})

    def test_route_catalog_methods(self) -> None:
        self.assertIn("/v1/users", ENTERPRISE_IT_ROUTES)
        self.assertEqual(ENTERPRISE_IT_ROUTES["/v1/users"], ("GET",))
        self.assertIn("POST", ENTERPRISE_IT_ROUTES["/v1/tickets"])


if __name__ == "__main__":
    unittest.main()
