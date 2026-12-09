from __future__ import annotations

from typing import Any


def validate_scenario_graph(graph: dict[str, Any], schema: dict[str, Any] | None = None) -> list[str]:
    errors: list[str] = []
    if schema is not None:
        try:
            from jsonschema import Draft202012Validator

            errors.extend(e.message for e in Draft202012Validator(schema).iter_errors(graph))
        except ImportError:
            errors.append("jsonschema not installed; skipped schema validation")
    entity_ids = {e["entity_id"] for e in graph.get("entities", [])}
    for rel in graph.get("relationships", []):
        if rel.get("source_id") not in entity_ids:
            errors.append(f"missing source entity {rel.get('source_id')}")
        if rel.get("target_id") not in entity_ids:
            errors.append(f"missing target entity {rel.get('target_id')}")
    return errors