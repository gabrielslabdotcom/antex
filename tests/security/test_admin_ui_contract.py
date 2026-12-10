import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
ADMIN_UI_HTML = ROOT / "apps" / "admin-ui" / "static" / "index.html"


class TestAdminUiContract(unittest.TestCase):
    def test_admin_ui_does_not_use_local_storage(self) -> None:
        html = ADMIN_UI_HTML.read_text(encoding="utf-8")
        self.assertNotIn("localStorage", html)
        self.assertNotIn("antexAdminToken", html)
        self.assertIn("/v1/auth/session", html)
        self.assertIn("/v1/auth/logout", html)
        self.assertIn("X-Antex-Csrf-Token", html)


if __name__ == "__main__":
    unittest.main()
