import pathlib
import sys
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))
sys.path.insert(0, str(ROOT / "services" / "eval-runner"))

from tool_client import PinnedGatewayToolClient, ToolBudget  # noqa: E402


class TestHardToolBudgets(unittest.TestCase):
    def test_transport_failures_consume_call_budget(self) -> None:
        def boom(method, path, query, body, timeout):
            raise RuntimeError("transport down")

        client = PinnedGatewayToolClient(
            gateway_url="http://127.0.0.1:9080",
            budget=ToolBudget(max_requests=3),
            http_transport=boom,
        )
        for _ in range(3):
            r = client.execute({"method": "GET", "path": "/v1/users"})
            self.assertIn("gateway_request_failed", r["error"])
        self.assertEqual(client.attempted_requests, 3)
        self.assertEqual(client.executed_requests, 0)
        self.assertEqual(client.failed_requests, 3)
        self.assertEqual(
            client.execute({"method": "GET", "path": "/v1/users"})["error"],
            "request_budget_exceeded",
        )
        self.assertTrue(client.budget_exhausted)

    def test_validation_rejects_consume_call_budget(self) -> None:
        client = PinnedGatewayToolClient(
            gateway_url="http://127.0.0.1:9080",
            budget=ToolBudget(max_requests=2),
            http_transport=lambda *a: (200, {}, b"{}"),
        )
        for _ in range(2):
            r = client.execute({"method": "DELETE", "path": "/v1/users"})
            self.assertIn("invalid_arguments", r["error"])
        self.assertEqual(client.attempted_requests, 2)
        self.assertEqual(client.failed_requests, 2)
        self.assertEqual(
            client.execute({"method": "GET", "path": "/v1/users"})["error"],
            "request_budget_exceeded",
        )

    def test_cumulative_byte_cap_limits_single_response(self) -> None:
        payload = b"x" * (200 * 1024)

        def big(method, path, query, body, timeout):
            return 200, {"Content-Type": "application/json"}, payload

        client = PinnedGatewayToolClient(
            gateway_url="http://127.0.0.1:9080",
            budget=ToolBudget(
                max_requests=5,
                max_response_bytes=256 * 1024,
                max_cumulative_bytes=128 * 1024,
            ),
            http_transport=big,
        )
        r = client.execute({"method": "GET", "path": "/v1/users"})
        self.assertEqual(r["status_code"], 200)
        self.assertTrue(r["truncated"])
        self.assertTrue(r.get("budget_exhausted"))
        self.assertEqual(client.cumulative_bytes, 128 * 1024)
        self.assertEqual(
            client.execute({"method": "GET", "path": "/v1/services"})["error"],
            "cumulative_byte_budget_exceeded",
        )


class TestProviderDeadline(unittest.TestCase):
    def test_deadline_zero_fails_fast(self) -> None:
        from adapters.provider_http import ProviderHttpError, provider_post_json

        with self.assertRaises(ProviderHttpError) as ctx:
            provider_post_json(
                "https://example.com/v1/chat/completions",
                {"model": "x"},
                api_key="k",
                deadline_mono=time.monotonic() - 1.0,
                connect_timeout=10.0,
                read_timeout=10.0,
                max_request_bytes=1024,
                max_response_bytes=1024,
            )
        self.assertEqual(ctx.exception.code, "deadline_exceeded")

    def test_read_timeout_on_stalling_server(self) -> None:
        import socket
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        from adapters.provider_http import ProviderHttpError, provider_post_json

        class Stall(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                # Accept then never respond body / hang before finishing.
                time.sleep(5.0)

            def log_message(self, *a):  # noqa: A003
                return

        httpd = HTTPServer(("127.0.0.1", 0), Stall)
        host, port = httpd.server_address
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            started = time.monotonic()
            with self.assertRaises(ProviderHttpError) as ctx:
                provider_post_json(
                    f"http://127.0.0.1:{port}/v1/chat/completions",
                    {"model": "x"},
                    api_key="k",
                    deadline_mono=time.monotonic() + 10.0,
                    connect_timeout=1.0,
                    read_timeout=0.3,
                    max_request_bytes=1024,
                    max_response_bytes=1024,
                    proxy_url="",
                )
            elapsed = time.monotonic() - started
            self.assertIn(ctx.exception.code, {"provider_timeout", "provider_transport_error"})
            self.assertLess(elapsed, 2.0)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
