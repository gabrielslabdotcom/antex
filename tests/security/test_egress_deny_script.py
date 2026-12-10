import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
EGRESS_SCRIPT = ROOT / "deploy" / "hardening" / "antex-egress-deny.sh"


class TestEgressDenyScript(unittest.TestCase):
    def test_egress_script_targets_gateway_and_drops_outbound(self) -> None:
        self.assertTrue(EGRESS_SCRIPT.is_file())
        text = EGRESS_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("antex-gateway", text)
        self.assertIn("DOCKER-USER", text)
        self.assertIn("-j DROP", text)


if __name__ == "__main__":
    unittest.main()
