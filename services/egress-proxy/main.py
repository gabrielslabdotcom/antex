"""Antex controlled provider egress proxy.

Accepts HTTPS CONNECT only. Resolves destinations, validates IPs against a
deny policy, and connects to the validated address (no check-then-connect gap).
Audits decisions without recording secrets or headers.

Resource bounds:
- Maximum concurrent connections (semaphore; 503 when exhausted).
- Maximum header lines and aggregate header bytes.
- Header-read timeout.
- Strict CONNECT request-line validation.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import select
import socket
import socketserver
import threading
import time
from typing import Iterable
from urllib.parse import urlparse

LISTEN_HOST = os.environ.get("ANTEX_EGRESS_LISTEN_HOST", "0.0.0.0")
LISTEN_PORT = int(os.environ.get("ANTEX_EGRESS_LISTEN_PORT", "3128"))
CONNECT_TIMEOUT = float(os.environ.get("ANTEX_EGRESS_CONNECT_TIMEOUT", "10"))
IDLE_TIMEOUT = float(os.environ.get("ANTEX_EGRESS_IDLE_TIMEOUT", "60"))
HEADER_TIMEOUT = float(os.environ.get("ANTEX_EGRESS_HEADER_TIMEOUT", "10"))
MAX_TUNNEL_BYTES = int(os.environ.get("ANTEX_EGRESS_MAX_TUNNEL_BYTES", str(8 * 1024 * 1024)))
MAX_CONNECTIONS = int(os.environ.get("ANTEX_EGRESS_MAX_CONNECTIONS", "16"))
MAX_HEADER_LINES = int(os.environ.get("ANTEX_EGRESS_MAX_HEADER_LINES", "64"))
MAX_HEADER_BYTES = int(os.environ.get("ANTEX_EGRESS_MAX_HEADER_BYTES", str(16 * 1024)))
AUDIT_PATH = os.environ.get("ANTEX_EGRESS_AUDIT_PATH", "")

CONNECT_LINE_RE = re.compile(
    r"^CONNECT (?P<host>[A-Za-z0-9.-]{1,253}):(?P<port>[0-9]{1,5}) HTTP/1\.[01]$"
)


def _parse_allowlist(raw: str) -> set[tuple[str, int]]:
    """Parse exact host:port allowlist entries (comma or whitespace separated)."""
    out: set[tuple[str, int]] = set()
    for part in raw.replace(",", " ").split():
        part = part.strip().lower()
        if not part:
            continue
        if "://" in part:
            parsed = urlparse(part)
            host = (parsed.hostname or "").lower()
            port = parsed.port or 443
        elif ":" in part:
            host, _, port_s = part.rpartition(":")
            host = host.lower()
            port = int(port_s)
        else:
            host, port = part, 443
        if not host or port <= 0 or port > 65535:
            raise ValueError(f"invalid allowlist entry: {part!r}")
        out.add((host, port))
    return out


ALLOWLIST = _parse_allowlist(os.environ.get("ANTEX_EGRESS_ALLOWLIST", ""))


def is_prohibited_ip(addr: str) -> bool:
    """Return True if addr must never be used as a provider destination."""
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return True

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    if ip.is_loopback or ip.is_private or ip.is_link_local:
        return True
    if ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return True
    if ip in ipaddress.ip_network("100.64.0.0/10"):
        return True
    if str(ip) in {"169.254.169.254", "169.254.170.2"}:
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip in ipaddress.ip_network("fd00::/8"):
        return True
    return False


def audit(event: dict) -> None:
    event = dict(event)
    event.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    line = json.dumps(event, separators=(",", ":"), sort_keys=True)
    print(line, flush=True)
    if AUDIT_PATH:
        try:
            with open(AUDIT_PATH, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass


def resolve_and_validate(host: str, port: int) -> list[tuple[str, int]]:
    """Resolve host and return only non-prohibited (ip, port) pairs."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise PermissionError(f"dns_resolution_failed: {exc}") from exc

    validated: list[tuple[str, int]] = []
    seen: set[str] = set()
    for family, _, _, _, sockaddr in infos:
        ip = sockaddr[0]
        if ip in seen:
            continue
        seen.add(ip)
        if is_prohibited_ip(ip):
            audit(
                {
                    "event": "egress_denied",
                    "reason": "prohibited_ip",
                    "host": host,
                    "port": port,
                    "resolved_ip": ip,
                }
            )
            raise PermissionError(f"prohibited_ip: {ip}")
        validated.append((ip, port if family == socket.AF_INET else sockaddr[1]))
    if not validated:
        raise PermissionError("no_valid_addresses")
    return validated


def connect_validated(host: str, port: int) -> socket.socket:
    """Connect using a previously validated address list (pin first valid)."""
    addresses = resolve_and_validate(host, port)
    last_err: Exception | None = None
    for ip, dest_port in addresses:
        try:
            sock = socket.create_connection((ip, dest_port), timeout=CONNECT_TIMEOUT)
            peer_ip = sock.getpeername()[0]
            if is_prohibited_ip(peer_ip):
                sock.close()
                raise PermissionError(f"prohibited_peer: {peer_ip}")
            audit(
                {
                    "event": "egress_allowed",
                    "host": host,
                    "port": port,
                    "resolved_ip": peer_ip,
                }
            )
            return sock
        except OSError as exc:
            last_err = exc
            continue
    raise ConnectionError(f"connect_failed: {last_err}")


def _reply_raw(sock: socket.socket, code: int, reason: str) -> None:
    msg = f"HTTP/1.1 {code} {reason}\r\nProxy-Agent: antex-egress/0.4.2\r\n\r\n"
    try:
        sock.sendall(msg.encode("latin-1"))
    except OSError:
        pass


class EgressProxyHandler(socketserver.StreamRequestHandler):
    def setup(self) -> None:
        super().setup()
        try:
            self.connection.settimeout(HEADER_TIMEOUT)
        except OSError:
            pass

    def handle(self) -> None:
        try:
            request_line = self.rfile.readline(4096).decode("latin-1", errors="replace").rstrip("\r\n")
        except (OSError, TimeoutError):
            audit({"event": "egress_denied", "reason": "header_timeout"})
            return
        if not request_line:
            return

        match = CONNECT_LINE_RE.match(request_line)
        if not match:
            # Distinguish method vs malformed for clearer audits.
            parts = request_line.split()
            if parts and parts[0].upper() != "CONNECT":
                self._reply(405, "Method Not Allowed")
                audit(
                    {
                        "event": "egress_denied",
                        "reason": "method_not_allowed",
                        "method": parts[0].upper()[:16],
                    }
                )
            else:
                self._reply(400, "Bad Request")
                audit(
                    {
                        "event": "egress_denied",
                        "reason": "bad_request_line",
                        "line": request_line[:80],
                    }
                )
            return

        host = match.group("host").lower()
        try:
            port = int(match.group("port"))
        except ValueError:
            self._reply(400, "Bad Request")
            return
        if port <= 0 or port > 65535:
            self._reply(400, "Bad Request")
            return

        # Consume headers with count and byte limits (never log header values).
        header_lines = 0
        header_bytes = len(request_line) + 2
        while True:
            try:
                line = self.rfile.readline(4096)
            except (OSError, TimeoutError):
                audit({"event": "egress_denied", "reason": "header_timeout"})
                return
            if line == b"":
                # Client closed before completing headers — do not proceed to CONNECT.
                audit({"event": "egress_denied", "reason": "headers_incomplete"})
                return
            if line in (b"\r\n", b"\n"):
                break
            header_lines += 1
            header_bytes += len(line)
            if header_lines > MAX_HEADER_LINES or header_bytes > MAX_HEADER_BYTES:
                self._reply(431, "Request Header Fields Too Large")
                audit(
                    {
                        "event": "egress_denied",
                        "reason": "headers_too_large",
                        "header_lines": header_lines,
                        "header_bytes": header_bytes,
                    }
                )
                return

        if (host, port) not in ALLOWLIST:
            self._reply(403, "Forbidden")
            audit(
                {
                    "event": "egress_denied",
                    "reason": "not_allowlisted",
                    "host": host,
                    "port": port,
                }
            )
            return

        try:
            upstream = connect_validated(host, port)
        except PermissionError as exc:
            self._reply(403, "Forbidden")
            audit(
                {
                    "event": "egress_denied",
                    "reason": str(exc),
                    "host": host,
                    "port": port,
                }
            )
            return
        except Exception as exc:
            self._reply(502, "Bad Gateway")
            audit(
                {
                    "event": "egress_denied",
                    "reason": f"upstream_error:{exc}",
                    "host": host,
                    "port": port,
                }
            )
            return

        try:
            self._reply(200, "Connection Established")
            # Tunnel may run longer than header timeout.
            try:
                self.connection.settimeout(None)
            except OSError:
                pass
            self._tunnel(self.connection, upstream)
        finally:
            try:
                upstream.close()
            except OSError:
                pass

    def _reply(self, code: int, reason: str) -> None:
        msg = f"HTTP/1.1 {code} {reason}\r\nProxy-Agent: antex-egress/0.4.2\r\n\r\n"
        try:
            self.wfile.write(msg.encode("latin-1"))
            self.wfile.flush()
        except OSError:
            pass

    def _tunnel(self, client: socket.socket, upstream: socket.socket) -> None:
        client.setblocking(False)
        upstream.setblocking(False)
        total = 0
        sockets = [client, upstream]
        while total < MAX_TUNNEL_BYTES:
            readable, _, errored = select.select(sockets, [], sockets, IDLE_TIMEOUT)
            if errored or not readable:
                break
            for src in readable:
                dst = upstream if src is client else client
                try:
                    data = src.recv(65536)
                except OSError:
                    return
                if not data:
                    return
                total += len(data)
                if total > MAX_TUNNEL_BYTES:
                    audit({"event": "egress_closed", "reason": "max_tunnel_bytes", "bytes": total})
                    return
                try:
                    dst.sendall(data)
                except OSError:
                    return


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, RequestHandlerClass, max_connections: int = MAX_CONNECTIONS):
        self._conn_sem = threading.BoundedSemaphore(max(1, int(max_connections)))
        self.max_connections = max(1, int(max_connections))
        super().__init__(server_address, RequestHandlerClass)

    def process_request(self, request, client_address) -> None:
        if not self._conn_sem.acquire(blocking=False):
            audit(
                {
                    "event": "egress_denied",
                    "reason": "max_connections",
                    "max_connections": self.max_connections,
                }
            )
            _reply_raw(request, 503, "Service Unavailable")
            try:
                request.close()
            except OSError:
                pass
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._conn_sem.release()
            raise

    def shutdown_request(self, request) -> None:
        try:
            super().shutdown_request(request)
        finally:
            try:
                self._conn_sem.release()
            except ValueError:
                # Released already (e.g. process_request failed before thread start).
                pass


def serve(
    allowlist: Iterable[tuple[str, int]] | None = None,
    *,
    max_connections: int | None = None,
) -> ThreadedTCPServer:
    global ALLOWLIST
    if allowlist is not None:
        ALLOWLIST = set(allowlist)
    caps = MAX_CONNECTIONS if max_connections is None else max_connections
    server = ThreadedTCPServer((LISTEN_HOST, LISTEN_PORT), EgressProxyHandler, max_connections=caps)
    return server


def main() -> None:
    if not ALLOWLIST:
        raise SystemExit("ANTEX_EGRESS_ALLOWLIST must contain at least one host:port")
    server = serve()
    audit(
        {
            "event": "egress_proxy_start",
            "listen": f"{LISTEN_HOST}:{LISTEN_PORT}",
            "allowlist": sorted(f"{h}:{p}" for h, p in ALLOWLIST),
            "max_connections": server.max_connections,
            "max_header_lines": MAX_HEADER_LINES,
            "max_header_bytes": MAX_HEADER_BYTES,
            "header_timeout": HEADER_TIMEOUT,
        }
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
