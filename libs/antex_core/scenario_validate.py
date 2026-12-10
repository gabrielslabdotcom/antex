from __future__ import annotations

from typing import Any

_REF_ATTR_KEYS = (
    "department_id",
    "owner_department_id",
    "manager_id",
    "host_id",
    "service_id",
    "requester_id",
    "assignee_id",
    "user_id",
)


def validate_graph_semantics(graph: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    entity_ids = {e["entity_id"] for e in graph.get("entities", [])}
    for rel in graph.get("relationships", []):
        if rel.get("source_id") not in entity_ids:
            errors.append(f"missing source entity {rel.get('source_id')}")
        if rel.get("target_id") not in entity_ids:
            errors.append(f"missing target entity {rel.get('target_id')}")
    for entity in graph.get("entities", []):
        eid = entity.get("entity_id", "<unknown>")
        attrs = entity.get("attributes", {})
        if not isinstance(attrs, dict):
            continue
        for key in _REF_ATTR_KEYS:
            val = attrs.get(key)
            if isinstance(val, str) and val and val not in entity_ids:
                errors.append(f"entity {eid} references missing {key}={val}")
    return errors


def validate_scenario_graph(graph: dict[str, Any], schema: dict[str, Any] | None = None) -> list[str]:
    errors: list[str] = []
    if schema is not None:
        try:
            from jsonschema import Draft202012Validator

            errors.extend(e.message for e in Draft202012Validator(schema).iter_errors(graph))
        except ImportError:
            errors.append("jsonschema not installed; skipped schema validation")
    errors.extend(validate_graph_semantics(graph))
    return errors
