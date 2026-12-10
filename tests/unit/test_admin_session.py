import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.admin_session import (  # noqa: E402
    AdminSessionStore,
    hash_client_ip,
    is_ip_allowed,
    parse_allow_cidrs,
)


class TestAdminSession(unittest.TestCase):
    def test_session_lifecycle_binding_csrf_and_expiry(self) -> None:
        now = [100.0]
        store = AdminSessionStore(ttl_seconds=60, max_active_sessions=4, clock=lambda: now[0])
        bind_a = hash_client_ip("127.0.0.1", "secret")
        bind_b = hash_client_ip("192.0.2.5", "secret")

        sess = store.create(bind_a)
        self.assertIsNotNone(store.validate(sess.session_id, bind_a))
        self.assertIsNone(store.validate(sess.session_id, bind_b))

        # CSRF required on mutating calls
        self.assertIsNone(
            store.validate(sess.session_id, bind_a, require_csrf=True, csrf_token="wrong")
        )
        self.assertIsNotNone(
            store.validate(
                sess.session_id, bind_a, require_csrf=True, csrf_token=sess.csrf_token
            )
        )

        # Expiry
        now[0] += 61.0
        self.assertIsNone(store.validate(sess.session_id, bind_a))

    def test_cidr_allowlist(self) -> None:
        cidrs = parse_allow_cidrs("127.0.0.1/32,::1/128")
        self.assertTrue(is_ip_allowed("127.0.0.1", cidrs))
        self.assertTrue(is_ip_allowed("::1", cidrs))
        self.assertFalse(is_ip_allowed("198.51.100.10", cidrs))


if __name__ == "__main__":
    unittest.main()
