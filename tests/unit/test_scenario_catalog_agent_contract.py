import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.enterprise_contract import (  # noqa: E402
    assert_agent_safe_body,
    assert_agent_safe_headers,
)
from antex_core.generate_enterprise_it import generate_enterprise_it  # noqa: E402
from antex_core.scenario_catalog import ScenarioCatalog  # noqa: E402


class TestScenarioCatalogAgentContract(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        active_path = pathlib.Path(self._tmp.name) / "active.json"
        active_path.write_text(
            json.dumps(generate_enterprise_it(42)), encoding="utf-8"
        )
        self.catalog = ScenarioCatalog(
            schemas_dir=ROOT / "schemas",
            active_path=active_path,
            default_seed=42,
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_supported_get_routes_return_clean_dtos(self) -> None:
        for route in [
            "/v1/users",
            "/v1/users/user-alice-42",
            "/v1/departments",
            "/v1/services",
            "/v1/services/svc-inventory-42",
            "/v1/assets/hosts",
            "/v1/docs",
            "/v1/docs/handbook",
        ]:
            res = self.catalog.resolve_route("GET", route)
            self.assertEqual(res.status_code, 200, f"Expected 200 for {route}")
            assert_agent_safe_body(res.body)
            assert_agent_safe_headers(res.headers)
            self.assertNotIn("organization", res.body)
            self.assertEqual(res.internal_meta["seed"], 42)
            self.assertEqual(res.internal_meta["scenario_id"], "enterprise-it-42")

    def test_unknown_route_returns_404_error_dto_not_stub(self) -> None:
        res = self.catalog.resolve_route("GET", "/v1/does-not-exist")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.body["error"]["code"], "not_found")
        assert_agent_safe_body(res.body)

    def test_wrong_method_returns_405_with_allow_header(self) -> None:
        res = self.catalog.resolve_route("DELETE", "/v1/users")
        self.assertEqual(res.status_code, 405)
        self.assertEqual(res.body["error"]["code"], "method_not_allowed")
        self.assertEqual(res.headers.get("Allow"), "GET")
        assert_agent_safe_body(res.body)
        assert_agent_safe_headers(res.headers)

    def test_missing_entity_id_returns_404(self) -> None:
        res = self.catalog.resolve_route("GET", "/v1/users/nonexistent-id")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.body["error"]["code"], "not_found")
        assert_agent_safe_body(res.body)

    def test_tickets_list_create_and_patch(self) -> None:
        res_list = self.catalog.resolve_route("GET", "/v1/tickets", session_id="s1")
        self.assertEqual(res_list.status_code, 200)
        self.assertGreaterEqual(res_list.body["total"], 2)
        assert_agent_safe_body(res_list.body)

        res_post = self.catalog.resolve_route(
            "POST",
            "/v1/tickets",
            session_id="s1",
            body={"title": "Rotate key", "priority": "high", "requester_id": "user-alice-42"},
        )
        self.assertEqual(res_post.status_code, 201)
        assert_agent_safe_body(res_post.body)
        tid = res_post.body["id"]

        res_patch = self.catalog.resolve_route(
            "PATCH",
            f"/v1/tickets/{tid}",
            session_id="s1",
            body={"status": "in_progress"},
        )
        self.assertEqual(res_patch.status_code, 200)
        self.assertEqual(res_patch.body["status"], "in_progress")
        assert_agent_safe_body(res_patch.body)


if __name__ == "__main__":
    unittest.main()
