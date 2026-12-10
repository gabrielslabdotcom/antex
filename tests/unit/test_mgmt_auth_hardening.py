import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.admin_session import is_ip_allowed, parse_allow_cidrs  # noqa: E402
from antex_core.gateway_safety import (  # noqa: E402
    BoundedRateLimiter,
    parse_trusted_proxies,
    resolve_client_ip,
)


class TestMgmtAuthHardening(unittest.TestCase):
    def test_testclient_is_denied_by_default_in_production(self) -> None:
        cidrs = parse_allow_cidrs("127.0.0.1/32,::1/128")
        self.assertFalse(is_ip_allowed("testclient", cidrs))
        self.assertTrue(is_ip_allowed("testclient", cidrs, allow_testclient=True))
        self.assertTrue(is_ip_allowed("127.0.0.1", cidrs))
        self.assertFalse(is_ip_allowed("192.168.1.50", cidrs))

    def test_auth_rate_limiter_caps_brute_force(self) -> None:
        limiter = BoundedRateLimiter(max_per_minute=3, max_keys=16)
        self.assertTrue(limiter.allow("127.0.0.1"))
        self.assertTrue(limiter.allow("127.0.0.1"))
        self.assertTrue(limiter.allow("127.0.0.1"))
        self.assertFalse(limiter.allow("127.0.0.1"))

    def test_untrusted_proxy_forwarded_header_ignored(self) -> None:
        trusted = parse_trusted_proxies("")
        ip = resolve_client_ip("203.0.113.5", {"x-forwarded-for": "127.0.0.1"}, trusted)
        self.assertEqual(ip, "203.0.113.5")


if __name__ == "__main__":
    unittest.main()
