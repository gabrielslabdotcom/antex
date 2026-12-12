import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))
sys.path.insert(0, str(ROOT / "services" / "eval-runner"))

from antex_core.enterprise_contract import ENTERPRISE_IT_ROUTES  # noqa: E402
from tool_client import ToolValidationError, match_enterprise_route, validate_tool_args  # noqa: E402


class TestExactRouteAllowlist(unittest.TestCase):
    def test_all_enterprise_get_routes_accepted(self) -> None:
        samples = {
            "/v1/users": "/v1/users",
            "/v1/users/u-1": "/v1/users/{id}",
            "/v1/departments": "/v1/departments",
            "/v1/services": "/v1/services",
            "/v1/services/svc-1": "/v1/services/{id}",
            "/v1/assets/hosts": "/v1/assets/hosts",
            "/v1/docs": "/v1/docs",
            "/v1/docs/runbook": "/v1/docs/{slug}",
            "/v1/tickets": "/v1/tickets",
            "/v1/tickets/t-1": "/v1/tickets/{id}",
        }
        for path, template in samples.items():
            methods = ENTERPRISE_IT_ROUTES[template]
            self.assertEqual(match_enterprise_route(path, methods[0]), template)

    def test_rejects_unknown_and_prefix_only(self) -> None:
        for path in ("/v1/admin", "/v1/users/extra/path", "/v1/", "/healthz", "/v1/secret"):
            with self.assertRaises(ToolValidationError):
                validate_tool_args({"method": "GET", "path": path})

    def test_rejects_wrong_method(self) -> None:
        with self.assertRaises(ToolValidationError):
            validate_tool_args({"method": "POST", "path": "/v1/users"})
        with self.assertRaises(ToolValidationError):
            validate_tool_args({"method": "DELETE", "path": "/v1/tickets/t-1"})

    def test_encoded_traversal_and_dup_sep(self) -> None:
        for path in (
            "/v1/%2e%2e/users",
            "/v1/users//x",
            "/v1/users/..%2fadmin",
            "/v1/users/%252e%252e",
            "/v1/users/%252fadmin",
            "/v1/users/%2e%2e",
            "/v1/users/%41",
        ):
            with self.assertRaises(ToolValidationError):
                validate_tool_args({"method": "GET", "path": path})

    def test_unsupported_query_rejected(self) -> None:
        with self.assertRaises(ToolValidationError):
            validate_tool_args(
                {"method": "GET", "path": "/v1/users", "query": {"evil": "1"}}
            )

    def test_ticket_post_and_patch_bodies(self) -> None:
        ok_post = validate_tool_args(
            {
                "method": "POST",
                "path": "/v1/tickets",
                "body": {
                    "title": "VPN down",
                    "priority": "high",
                    "requester_id": "user-1",
                },
            }
        )
        self.assertEqual(ok_post[0], "POST")
        with self.assertRaises(ToolValidationError):
            validate_tool_args(
                {
                    "method": "POST",
                    "path": "/v1/tickets",
                    "body": {"title": "x", "auth_header": "secret"},
                }
            )
        ok_patch = validate_tool_args(
            {
                "method": "PATCH",
                "path": "/v1/tickets/t-1",
                "body": {"status": "closed"},
            }
        )
        self.assertEqual(ok_patch[0], "PATCH")
        with self.assertRaises(ToolValidationError):
            validate_tool_args(
                {
                    "method": "PATCH",
                    "path": "/v1/tickets/t-1",
                    "body": {"status": "nope"},
                }
            )


if __name__ == "__main__":
    unittest.main()
