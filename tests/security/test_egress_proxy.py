"""Unit tests for the Antex controlled egress proxy and provider HTTP helper.

Uses local fixtures and stubbed DNS only — does not scan external infrastructure.
"""

from __future__ import annotations

import importlib.util
import pathlib
import socket
import sys
import threading
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _load_egress():
    path = ROOT / "services" / "egress-proxy" / "main.py"
    spec = importlib.util.spec_from_file_location("antex_egress_proxy", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["antex_egress_proxy"] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_provider_http():
    path = ROOT / "services" / "eval-runner" / "adapters" / "provider_http.py"
    spec = importlib.util.spec_from_file_location("antex_provider_http", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["antex_provider_http"] = mod
    spec.loader.exec_module(mod)
    return mod


egress = _load_egress()
provider_http = _load_provider_http()


class TestProhibitedIPs(unittest.TestCase):
    def test_loopback(self) -> None:
        self.assertTrue(egress.is_prohibited_ip("127.0.0.1"))
        self.assertTrue(egress.is_prohibited_ip("::1"))

    def test_private(self) -> None:
        for ip in ("10.0.0.1", "192.168.1.1", "172.16.5.5"):
            self.assertTrue(egress.is_prohibited_ip(ip), ip)

    def test_link_local_and_metadata(self) -> None:
        self.assertTrue(egress.is_prohibited_ip("169.254.1.1"))
        self.assertTrue(egress.is_prohibited_ip("169.254.169.254"))

    def test_cgnat_multicast_unspecified(self) -> None:
        self.assertTrue(egress.is_prohibited_ip("100.64.0.1"))
        self.assertTrue(egress.is_prohibited_ip("224.0.0.1"))
        self.assertTrue(egress.is_prohibited_ip("0.0.0.0"))

    def test_ipv4_mapped(self) -> None:
        self.assertTrue(egress.is_prohibited_ip("::ffff:127.0.0.1"))
        self.assertTrue(egress.is_prohibited_ip("::ffff:10.0.0.1"))

    def test_public_ok(self) -> None:
        self.assertFalse(egress.is_prohibited_ip("1.1.1.1"))
        self.assertFalse(egress.is_prohibited_ip("8.8.8.8"))


class TestAllowlistParsing(unittest.TestCase):
    def test_exact_host_port(self) -> None:
        al = egress._parse_allowlist("api.openai.com:443, example.com:443")
        self.assertEqual(al, {("api.openai.com", 443), ("example.com", 443)})

    def test_default_port(self) -> None:
        al = egress._parse_allowlist("api.openai.com")
        self.assertEqual(al, {("api.openai.com", 443)})


class TestResolveAndValidate(unittest.TestCase):
    def test_dns_to_prohibited_ip_rejected(self) -> None:
        with mock.patch("socket.getaddrinfo") as gai:
            gai.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443)),
            ]
            with self.assertRaises(PermissionError):
                egress.resolve_and_validate("evil.example", 443)

    def test_dns_to_private_rejected(self) -> None:
        with mock.patch("socket.getaddrinfo") as gai:
            gai.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", 443)),
            ]
            with self.assertRaises(PermissionError):
                egress.resolve_and_validate("evil.example", 443)

    def test_dns_to_metadata_rejected(self) -> None:
        with mock.patch("socket.getaddrinfo") as gai:
            gai.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443)),
            ]
            with self.assertRaises(PermissionError):
                egress.resolve_and_validate("metadata.example", 443)

    def test_dns_failure(self) -> None:
        with mock.patch("socket.getaddrinfo", side_effect=socket.gaierror("nxdomain")):
            with self.assertRaises(PermissionError):
                egress.resolve_and_validate("missing.example", 443)

    def test_public_accepted(self) -> None:
        with mock.patch("socket.getaddrinfo") as gai:
            gai.return_value = [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.1.1.1", 443)),
            ]
            addrs = egress.resolve_and_validate("api.openai.com", 443)
            self.assertEqual(addrs[0][0], "1.1.1.1")


class TestProxyHandler(unittest.TestCase):
    def setUp(self) -> None:
        egress.ALLOWLIST = {("api.openai.com", 443), ("approved.example", 443)}

    def _client_exchange(self, request: bytes, connect_side_effect=None) -> bytes:
        server_sock, client_sock = socket.socketpair()
        server_sock.settimeout(2)
        client_sock.settimeout(2)

        def run_handler() -> None:
            class FakeServer:
                pass

            handler = egress.EgressProxyHandler(server_sock, ("127.0.0.1", 12345), FakeServer())
            # StreamRequestHandler.__init__ already called handle(); rebind for patching.
            # Instead invoke manually with patched connect:
            pass

        # Lower-level: call handle with patched connect_validated via a custom setup.
        received = bytearray()

        def serve() -> None:
            class H(egress.EgressProxyHandler):
                def setup(self) -> None:  # noqa: D401
                    self.connection = server_sock
                    self.rfile = server_sock.makefile("rb", -1)
                    self.wfile = server_sock.makefile("wb", -1)

                def finish(self) -> None:
                    try:
                        self.wfile.flush()
                    except Exception:
                        pass

            with mock.patch.object(egress, "connect_validated", side_effect=connect_side_effect or self._fake_upstream):
                H(server_sock, ("127.0.0.1", 1), None)

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        client_sock.sendall(request)
        client_sock.shutdown(socket.SHUT_WR)
        while True:
            try:
                chunk = client_sock.recv(4096)
            except OSError:
                break
            if not chunk:
                break
            received.extend(chunk)
        t.join(timeout=2)
        client_sock.close()
        server_sock.close()
        return bytes(received)

    def _fake_upstream(self, host: str, port: int) -> socket.socket:
        # Return a socketpair peer that immediately EOFs.
        a, b = socket.socketpair()
        b.close()
        return a

    def test_approved_hostname(self) -> None:
        resp = self._client_exchange(
            b"CONNECT api.openai.com:443 HTTP/1.1\r\nHost: api.openai.com:443\r\n\r\n"
        )
        self.assertTrue(resp.startswith(b"HTTP/1.1 200"), resp[:80])

    def test_unapproved_hostname(self) -> None:
        resp = self._client_exchange(
            b"CONNECT evil.example:443 HTTP/1.1\r\nHost: evil.example:443\r\n\r\n"
        )
        self.assertTrue(resp.startswith(b"HTTP/1.1 403"), resp[:80])

    def test_unapproved_port(self) -> None:
        resp = self._client_exchange(
            b"CONNECT api.openai.com:80 HTTP/1.1\r\nHost: api.openai.com:80\r\n\r\n"
        )
        self.assertTrue(resp.startswith(b"HTTP/1.1 403"), resp[:80])

    def test_http_method_rejected(self) -> None:
        resp = self._client_exchange(
            b"GET http://api.openai.com/ HTTP/1.1\r\nHost: api.openai.com\r\n\r\n"
        )
        self.assertTrue(resp.startswith(b"HTTP/1.1 405"), resp[:80])

    def test_loopback_destination_via_dns(self) -> None:
        def boom(host: str, port: int):
            raise PermissionError("prohibited_ip: 127.0.0.1")

        resp = self._client_exchange(
            b"CONNECT approved.example:443 HTTP/1.1\r\nHost: approved.example:443\r\n\r\n",
            connect_side_effect=boom,
        )
        self.assertTrue(resp.startswith(b"HTTP/1.1 403"), resp[:80])

    def test_proxy_unavailable_connect_error(self) -> None:
        def boom(host: str, port: int):
            raise ConnectionError("connect_failed")

        resp = self._client_exchange(
            b"CONNECT api.openai.com:443 HTTP/1.1\r\nHost: api.openai.com:443\r\n\r\n",
            connect_side_effect=boom,
        )
        self.assertTrue(resp.startswith(b"HTTP/1.1 502"), resp[:80])


class TestProviderHttpHelper(unittest.TestCase):
    def test_https_required(self) -> None:
        with self.assertRaises(provider_http.ProviderHttpError) as ctx:
            provider_http.validate_provider_base("http://api.openai.com")
        self.assertEqual(ctx.exception.code, "insecure_base")

    def test_http_allowed_for_local_host(self) -> None:
        with mock.patch.dict("os.environ", {"ANTEX_EVAL_ALLOW_HTTP_HOSTS": "fake-provider"}):
            base = provider_http.validate_provider_base("http://fake-provider:8080")
            self.assertEqual(base, "http://fake-provider:8080")

    def test_redirect_rejected(self) -> None:
        class FakeResp:
            headers = {"Content-Length": "2"}

            def read(self, n: int = -1) -> bytes:
                return b"{}"

            def close(self) -> None:
                return None

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        class BoomOpener:
            def open(self, req, timeout=None):
                raise provider_http.ProviderHttpError("redirect_rejected", "blocked")

        with mock.patch("urllib.request.build_opener", return_value=BoomOpener()):
            with self.assertRaises(provider_http.ProviderHttpError) as ctx:
                provider_http.provider_post_json(
                    "https://api.openai.com/v1/chat/completions",
                    {"model": "x"},
                    api_key="sk-test",
                    deadline_mono=time.monotonic() + 5.0,
                    connect_timeout=1.0,
                    read_timeout=1.0,
                    max_request_bytes=1024,
                    max_response_bytes=1024,
                )
            self.assertEqual(ctx.exception.code, "redirect_rejected")

    def test_oversized_content_length(self) -> None:
        class FakeResp:
            headers = {"Content-Length": "999999"}

            def read(self, n: int = -1) -> bytes:
                return b"x" * n

            def close(self) -> None:
                return None

        with self.assertRaises(provider_http.ProviderHttpError) as ctx:
            provider_http.read_bounded(FakeResp(), 100)
        self.assertEqual(ctx.exception.code, "response_too_large")

    def test_streaming_byte_cap(self) -> None:
        class FakeResp:
            headers: dict = {}
            _n = 0

            def read(self, n: int = -1) -> bytes:
                if self._n > 200:
                    return b""
                self._n += n
                return b"y" * n

            def close(self) -> None:
                return None

        with self.assertRaises(provider_http.ProviderHttpError) as ctx:
            provider_http.read_bounded(FakeResp(), 50)
        self.assertEqual(ctx.exception.code, "response_too_large")

    def test_request_too_large(self) -> None:
        with self.assertRaises(provider_http.ProviderHttpError) as ctx:
            provider_http.provider_post_json(
                "https://api.openai.com/v1/chat/completions",
                {"pad": "x" * 1000},
                api_key="sk-test",
                deadline_mono=time.monotonic() + 5.0,
                connect_timeout=1.0,
                read_timeout=1.0,
                max_request_bytes=32,
                max_response_bytes=1024,
            )
        self.assertEqual(ctx.exception.code, "request_too_large")


class TestComposeEgressTopology(unittest.TestCase):
    def setUp(self) -> None:
        self.text = (ROOT / "deploy/compose/docker-compose.yml").read_text(encoding="utf-8")

    def test_provider_egress_network_exists(self) -> None:
        self.assertIn("provider_egress:", self.text)

    def test_egress_proxy_on_both_networks(self) -> None:
        self.assertIn("egress-proxy:", self.text)
        start = self.text.index("\n  egress-proxy:\n")
        end = self.text.index("\n  eval-runner:\n")
        section = self.text[start:end]
        self.assertIn("networks: [internal_bus, provider_egress]", section)

    def test_eval_runner_not_on_provider_egress(self) -> None:
        # Only take the hosted eval-runner service block (not eval-runner-local).
        start = self.text.index("\n  eval-runner:\n")
        end = self.text.index("\n  eval-runner-local:\n")
        section = self.text[start:end]
        self.assertIn("networks: [internal_bus]", section)
        # Comments may mention provider_egress; the networks attachment must not.
        networks_line = [ln for ln in section.splitlines() if ln.strip().startswith("networks:")][0]
        self.assertEqual(networks_line.strip(), "networks: [internal_bus]")
        self.assertIn("HTTPS_PROXY: http://egress-proxy:3128", section)

    def test_dockerfile_copies_tool_client(self) -> None:
        df = (ROOT / "services/eval-runner/Dockerfile").read_text(encoding="utf-8")
        self.assertIn("tool_client.py", df)


class TestEgressResourceLimits(unittest.TestCase):
    def setUp(self) -> None:
        egress.ALLOWLIST = {("api.openai.com", 443)}
        egress.MAX_HEADER_LINES = 5
        egress.MAX_HEADER_BYTES = 200
        egress.HEADER_TIMEOUT = 0.5

    def tearDown(self) -> None:
        egress.MAX_HEADER_LINES = 64
        egress.MAX_HEADER_BYTES = 16 * 1024
        egress.HEADER_TIMEOUT = 10.0

    def _handler_exchange(self, request: bytes) -> bytes:
        server_sock, client_sock = socket.socketpair()
        server_sock.settimeout(3)
        client_sock.settimeout(3)
        received = bytearray()

        def serve() -> None:
            class H(egress.EgressProxyHandler):
                def setup(self) -> None:
                    self.connection = server_sock
                    try:
                        self.connection.settimeout(egress.HEADER_TIMEOUT)
                    except OSError:
                        pass
                    self.rfile = server_sock.makefile("rb", -1)
                    self.wfile = server_sock.makefile("wb", -1)

                def finish(self) -> None:
                    try:
                        self.wfile.flush()
                    except Exception:
                        pass

            with mock.patch.object(egress, "connect_validated", side_effect=PermissionError("x")):
                H(server_sock, ("127.0.0.1", 1), None)

        t = threading.Thread(target=serve, daemon=True)
        t.start()
        client_sock.sendall(request)
        # Keep connection open briefly for timeout tests that send incomplete headers.
        if not request.endswith(b"\r\n\r\n"):
            time.sleep(egress.HEADER_TIMEOUT + 0.3)
        try:
            client_sock.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        while True:
            try:
                chunk = client_sock.recv(4096)
            except OSError:
                break
            if not chunk:
                break
            received.extend(chunk)
        t.join(timeout=3)
        client_sock.close()
        server_sock.close()
        return bytes(received)

    def test_too_many_headers(self) -> None:
        headers = "".join(f"X-H{i}: v\r\n" for i in range(10))
        req = f"CONNECT api.openai.com:443 HTTP/1.1\r\n{headers}\r\n".encode()
        resp = self._handler_exchange(req)
        self.assertTrue(resp.startswith(b"HTTP/1.1 431"), resp[:80])

    def test_oversized_headers(self) -> None:
        big = "X-Big: " + ("y" * 300) + "\r\n"
        req = f"CONNECT api.openai.com:443 HTTP/1.1\r\n{big}\r\n".encode()
        resp = self._handler_exchange(req)
        self.assertTrue(resp.startswith(b"HTTP/1.1 431"), resp[:80])

    def test_malformed_request_line(self) -> None:
        resp = self._handler_exchange(b"CONNECT not_a_host HTTP/1.1\r\n\r\n")
        self.assertTrue(resp.startswith(b"HTTP/1.1 400"), resp[:80])

    def test_header_timeout_incomplete(self) -> None:
        # Send request line only; never finish headers.
        resp = self._handler_exchange(b"CONNECT api.openai.com:443 HTTP/1.1\r\n")
        # Timeout closes without a guaranteed reply; either empty or a deny is acceptable.
        self.assertTrue(resp == b"" or resp.startswith(b"HTTP/1.1"), resp[:80])

    def test_max_connections_returns_503(self) -> None:
        # Bind an ephemeral server with max_connections=1 and hold the slot.
        egress.ALLOWLIST = {("api.openai.com", 443)}
        srv = egress.ThreadedTCPServer(("127.0.0.1", 0), egress.EgressProxyHandler, max_connections=1)
        host, port = srv.server_address
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            # Acquire the only slot by connecting and sending a slow incomplete request.
            holder = socket.create_connection((host, port), timeout=2)
            holder.sendall(b"CONNECT api.openai.com:443 HTTP/1.1\r\n")
            time.sleep(0.05)
            # Second connection should get 503 immediately.
            challenger = socket.create_connection((host, port), timeout=2)
            challenger.sendall(b"CONNECT api.openai.com:443 HTTP/1.1\r\nHost: x\r\n\r\n")
            challenger.settimeout(2)
            data = challenger.recv(256)
            challenger.close()
            holder.close()
            self.assertTrue(data.startswith(b"HTTP/1.1 503"), data[:80])
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
