import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
COMPOSE_FILE = ROOT / "deploy" / "compose" / "docker-compose.yml"


class TestComposeHardening(unittest.TestCase):
    def setUp(self) -> None:
        self.text = COMPOSE_FILE.read_text(encoding="utf-8")

    def test_no_docker_socket_mount(self) -> None:
        self.assertNotIn("docker.sock", self.text)

    def test_non_root_user_configured(self) -> None:
        self.assertIn('user: "10001:10001"', self.text)

    def test_capabilities_dropped_and_no_new_privileges(self) -> None:
        self.assertIn("cap_drop:", self.text)
        self.assertIn("[ALL]", self.text)
        self.assertIn("no-new-privileges:true", self.text)
        self.assertIn("read_only: true", self.text)

    def test_resource_limits_present(self) -> None:
        self.assertIn("cpus:", self.text)
        self.assertIn("mem_limit:", self.text)
        self.assertIn("pids_limit:", self.text)

    def test_deception_internal_network_isolated(self) -> None:
        self.assertIn("deception_internal:", self.text)
        self.assertIn("internal_bus:", self.text)
        self.assertGreaterEqual(self.text.count("internal: true"), 2)
        self.assertTrue(
            (ROOT / "deploy/hardening/antex-egress-deny.sh").is_file(),
            "egress deny script required for deception edge port publish",
        )

    def test_dockerfiles_use_non_root(self) -> None:
        for svc in ["control-api", "gateway"]:
            df = (ROOT / "apps" / svc / "Dockerfile").read_text(encoding="utf-8")
            self.assertIn("USER 10001:10001", df, f"{svc} Dockerfile must set non-root USER")

    def test_loopback_bind_defaults_and_mgmt_isolation(self) -> None:
        self.assertIn("${ANTEX_MGMT_BIND_IP:-127.0.0.1}:9443:9443", self.text)
        self.assertIn("${ANTEX_DECEPTION_BIND_IP:-127.0.0.1}:9080:9080", self.text)
        self.assertNotIn(":-0.0.0.0}:9443", self.text)
        self.assertNotIn(":-0.0.0.0}:9080", self.text)
        gateway_section = self.text.split("  gateway:", 1)[1].split("networks:", 1)[0]
        self.assertNotIn("mgmt", gateway_section)


if __name__ == "__main__":
    unittest.main()
