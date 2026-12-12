"""Ensure VERSION is the single source of truth for image tags and FastAPI versions."""

from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]


class TestVersionConsistency(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        cls.assertTrue(cls.version, "VERSION must be non-empty")

    def test_packaging_version_matches(self) -> None:
        pkg = (ROOT / "deploy" / "packaging" / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(pkg, self.version)

    def test_compose_image_tags(self) -> None:
        for path in (
            ROOT / "deploy" / "compose" / "docker-compose.yml",
            ROOT / "deploy" / "compose" / "docker-compose.integration.yml",
        ):
            text = path.read_text(encoding="utf-8")
            tags = re.findall(r"image:\s*antex-[a-z0-9-]+:([0-9]+\.[0-9]+\.[0-9]+)", text)
            self.assertTrue(tags, f"no antex image tags in {path}")
            for tag in tags:
                self.assertEqual(
                    tag,
                    self.version,
                    f"{path.name}: image tag {tag} != VERSION {self.version}",
                )

    def test_fastapi_versions(self) -> None:
        paths = [
            ROOT / "apps" / "control-api" / "main.py",
            ROOT / "services" / "event-pipeline" / "main.py",
            ROOT / "services" / "environment-engine" / "main.py",
            ROOT / "services" / "behavior-engine" / "main.py",
            ROOT / "services" / "policy-engine" / "main.py",
        ]
        for path in paths:
            text = path.read_text(encoding="utf-8")
            matches = re.findall(r'FastAPI\([^)]*version="([^"]+)"', text)
            self.assertTrue(matches, f"no FastAPI version= in {path}")
            for ver in matches:
                self.assertEqual(ver, self.version, f"{path}: FastAPI version {ver}")

    def test_ci_does_not_hardcode_image_version(self) -> None:
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertNotRegex(ci, r"antex-gateway:\d+\.\d+\.\d+")
        self.assertIn("steps.ver.outputs.version", ci)
        self.assertIn("--profile eval build", ci)


if __name__ == "__main__":
    unittest.main()
