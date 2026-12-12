"""Bounded, redirect-rejecting HTTP helper for provider API calls."""

from __future__ import annotations

import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse


class ProviderHttpError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _RejectRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        raise ProviderHttpError("redirect_rejected", f"provider redirect blocked: {code} -> {newurl}")


class _SplitTimeoutHTTPSConnection(http.client.HTTPSConnection):
    """HTTPSConnection with distinct connect vs read timeouts."""

    def __init__(self, *args: Any, connect_timeout: float, read_timeout: float, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._connect_timeout = connect_timeout
        self._read_timeout = read_timeout

    def connect(self) -> None:
        self.timeout = self._connect_timeout
        super().connect()
        if self.sock is not None:
            self.sock.settimeout(self._read_timeout)


class _SplitTimeoutHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *args: Any, connect_timeout: float, read_timeout: float, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._connect_timeout = connect_timeout
        self._read_timeout = read_timeout

    def connect(self) -> None:
        self.timeout = self._connect_timeout
        super().connect()
        if self.sock is not None:
            self.sock.settimeout(self._read_timeout)


class _SplitTimeoutHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, connect_timeout: float, read_timeout: float) -> None:
        super().__init__()
        self._connect_timeout = connect_timeout
        self._read_timeout = read_timeout

    def https_open(self, req):  # type: ignore[no-untyped-def]
        return self.do_open(
            lambda *a, **k: _SplitTimeoutHTTPSConnection(
                *a,
                connect_timeout=self._connect_timeout,
                read_timeout=self._read_timeout,
                **k,
            ),
            req,
        )


class _SplitTimeoutHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, connect_timeout: float, read_timeout: float) -> None:
        super().__init__()
        self._connect_timeout = connect_timeout
        self._read_timeout = read_timeout

    def http_open(self, req):  # type: ignore[no-untyped-def]
        return self.do_open(
            lambda *a, **k: _SplitTimeoutHTTPConnection(
                *a,
                connect_timeout=self._connect_timeout,
                read_timeout=self._read_timeout,
                **k,
            ),
            req,
        )


def validate_provider_base(api_base: str, *, allow_http_hosts: frozenset[str] | None = None) -> str:
    """Ensure provider base URL uses HTTPS unless host is an explicit local allowlist entry."""
    allow_http_hosts = allow_http_hosts or frozenset(
        h.strip().lower()
        for h in os.environ.get("ANTEX_EVAL_ALLOW_HTTP_HOSTS", "").split(",")
        if h.strip()
    )
    parsed = urlparse(api_base)
    if not parsed.scheme or not parsed.netloc:
        raise ProviderHttpError("invalid_base", "ANTEX_EVAL_API_BASE must be an absolute URL")
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "https":
        return api_base.rstrip("/")
    if parsed.scheme == "http" and host in allow_http_hosts:
        return api_base.rstrip("/")
    raise ProviderHttpError(
        "insecure_base",
        "ANTEX_EVAL_API_BASE must use https:// unless host is listed in ANTEX_EVAL_ALLOW_HTTP_HOSTS",
    )


def read_bounded(
    resp: Any,
    max_bytes: int,
    *,
    deadline_mono: float | None = None,
) -> bytes:
    """Read a response body with a hard byte cap. Content-Length is advisory only."""
    cl = resp.headers.get("Content-Length")
    if cl is not None:
        try:
            advertised = int(cl)
        except ValueError as exc:
            raise ProviderHttpError("invalid_content_length", "invalid Content-Length") from exc
        if advertised > max_bytes:
            raise ProviderHttpError(
                "response_too_large",
                f"Content-Length {advertised} exceeds max {max_bytes}",
            )
    chunks: list[bytes] = []
    total = 0
    while True:
        if deadline_mono is not None and time.monotonic() >= deadline_mono:
            try:
                resp.close()
            except Exception:
                pass
            raise ProviderHttpError("deadline_exceeded", "trial deadline exceeded while reading")
        to_read = min(65536, max_bytes - total + 1)
        if to_read <= 0:
            break
        chunk = resp.read(to_read)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            try:
                resp.close()
            except Exception:
                pass
            raise ProviderHttpError(
                "response_too_large",
                f"response exceeded max {max_bytes} bytes while streaming",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def provider_post_json(
    url: str,
    payload: dict[str, Any],
    *,
    api_key: str,
    deadline_mono: float,
    connect_timeout: float,
    read_timeout: float,
    max_request_bytes: int,
    max_response_bytes: int,
    proxy_url: str | None = None,
) -> dict[str, Any]:
    remaining = deadline_mono - time.monotonic()
    if remaining <= 0:
        raise ProviderHttpError("deadline_exceeded", "trial deadline already exceeded")

    raw = json.dumps(payload).encode("utf-8")
    if len(raw) > max_request_bytes:
        raise ProviderHttpError(
            "request_too_large",
            f"provider request {len(raw)} exceeds max {max_request_bytes}",
        )

    eff_connect = min(max(0.001, connect_timeout), remaining)
    eff_read = min(max(0.001, read_timeout), remaining)

    handlers: list[Any] = [
        _RejectRedirectHandler(),
        _SplitTimeoutHTTPHandler(eff_connect, eff_read),
        _SplitTimeoutHTTPSHandler(eff_connect, eff_read),
    ]
    effective_proxy = (
        proxy_url
        if proxy_url is not None
        else os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    )
    if effective_proxy:
        handlers.insert(0, urllib.request.ProxyHandler({"https": effective_proxy, "http": effective_proxy}))
    opener = urllib.request.build_opener(*handlers)

    req = urllib.request.Request(
        url,
        data=raw,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        # timeout= here is a fallback; connection class enforces split timeouts.
        with opener.open(req, timeout=eff_connect + eff_read) as resp:
            body = read_bounded(resp, max_response_bytes, deadline_mono=deadline_mono)
    except ProviderHttpError:
        raise
    except urllib.error.HTTPError as exc:
        try:
            _ = read_bounded(exc, min(4096, max_response_bytes), deadline_mono=deadline_mono)
        except Exception:
            pass
        raise ProviderHttpError("provider_http_error", f"provider HTTP {exc.code}") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise ProviderHttpError("provider_timeout", str(exc) or "provider timeout") from exc
    except Exception as exc:
        raise ProviderHttpError("provider_transport_error", str(exc)) from exc

    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderHttpError("invalid_json", "provider response is not valid JSON") from exc
    if not isinstance(data, dict):
        raise ProviderHttpError("invalid_json", "provider response must be a JSON object")
    return data
