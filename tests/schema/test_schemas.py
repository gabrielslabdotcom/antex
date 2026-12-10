import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMAS_DIR = ROOT / "schemas"
CONFIG_DIR = ROOT / "config"

EXPECTED_SCHEMAS = [
    "deception-event.v1.json",
    "resource-budget.v1.json",
    "session-lifecycle.v1.json",
    "scenario-graph.v1.json",
    "engagement-policy.v1.json",
    "threat-scoring-rules.v1.json",
    "evaluation-manifest.v1.json",
]


class TestPhase0SchemasAndDefaults(unittest.TestCase):
    def test_all_expected_schemas_exist_and_parse(self) -> None:
        for name in EXPECTED_SCHEMAS:
            path = SCHEMAS_DIR / name
            self.assertTrue(path.is_file(), f"Missing schema: {path}")
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(
                data.get("$schema"),
                "https://json-schema.org/draft/2020-12/schema",
                f"{name} must declare Draft 2020-12",
            )
            self.assertEqual(data.get("type"), "object")
            self.assertFalse(
                data.get("additionalProperties", True),
                f"{name} must set additionalProperties: false",
            )
            self.assertIn("schema_version", data.get("required", []))

    def test_branding_config(self) -> None:
        branding = json.loads((CONFIG_DIR / "branding.json").read_text(encoding="utf-8"))
        self.assertEqual(branding.get("product_name"), "Antex")
        self.assertEqual(branding.get("product_slug"), "antex")
        self.assertEqual(branding.get("schema_version"), "1.0")

    def test_resource_budget_defaults_satisfy_schema_bounds(self) -> None:
        schema = json.loads(
            (SCHEMAS_DIR / "resource-budget.v1.json").read_text(encoding="utf-8")
        )
        defaults = json.loads(
            (CONFIG_DIR / "resource-budget-defaults.v1.json").read_text(
                encoding="utf-8"
            )
        )

        # Check all required keys present and no extra keys
        required = set(schema["required"])
        self.assertEqual(set(defaults.keys()), required)

        props = schema["properties"]
        for key, value in defaults.items():
            spec = props[key]
            if "const" in spec:
                self.assertEqual(value, spec["const"], f"{key} must equal const")
            if spec.get("type") == "integer":
                self.assertIsInstance(value, int)
                self.assertNotIsInstance(value, bool)
                if "minimum" in spec:
                    self.assertGreaterEqual(value, spec["minimum"], f"{key} < minimum")
                if "maximum" in spec:
                    self.assertLessEqual(value, spec["maximum"], f"{key} > maximum")

        # Hard safety invariant: no external LLM calls in enforcement path
        self.assertIs(defaults["allow_external_model_calls"], False)

    def test_engagement_policy_schema_enforces_fail_closed(self) -> None:
        schema = json.loads(
            (SCHEMAS_DIR / "engagement-policy.v1.json").read_text(encoding="utf-8")
        )
        self.assertIn("fail_closed", schema["required"])
        self.assertIs(schema["properties"]["fail_closed"].get("const"), True)

    def test_threat_scoring_schema_enforces_deterministic_rules(self) -> None:
        schema = json.loads(
            (SCHEMAS_DIR / "threat-scoring-rules.v1.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            schema["properties"]["scoring_mode"].get("const"),
            "deterministic_rules",
        )


if __name__ == "__main__":
    unittest.main()
