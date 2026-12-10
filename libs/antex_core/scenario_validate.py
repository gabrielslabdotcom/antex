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


_TYPED_REF_EXPECTATIONS: dict[str, str] = {
    "department_id": "department",
    "owner_department_id": "department",
    "manager_id": "user",
    "host_id": "host",
    "service_id": "service",
    "requester_id": "user",
    "assignee_id": "user",
    "user_id": "user",
}


def evaluate_graph_invariants(graph: dict[str, Any]) -> dict[str, Any]:
    """Evaluate cross-service enterprise graph invariants as a first-class metric.

    Returns {passed, total, pass_rate, failures} where each invariant name maps
    to a list of concrete contradiction descriptions (empty when satisfied).
    """
    entities = graph.get("entities", [])
    by_id: dict[str, dict[str, Any]] = {}
    dup_errors: list[str] = []
    for ent in entities:
        eid = ent.get("entity_id")
        if eid in by_id:
            dup_errors.append(f"duplicate entity_id: {eid}")
        elif isinstance(eid, str):
            by_id[eid] = ent

    rel_errors: list[str] = []
    for rel in graph.get("relationships", []):
        if rel.get("source_id") not in by_id:
            rel_errors.append(f"missing source_id {rel.get('source_id')}")
        if rel.get("target_id") not in by_id:
            rel_errors.append(f"missing target_id {rel.get('target_id')}")

    typed_ref_errors: list[str] = []
    timestamp_errors: list[str] = []
    for ent in entities:
        eid = ent.get("entity_id", "<unknown>")
        attrs = ent.get("attributes", {})
        if not isinstance(attrs, dict):
            continue
        for key, expected_type in _TYPED_REF_EXPECTATIONS.items():
            val = attrs.get(key)
            if isinstance(val, str) and val:
                target = by_id.get(val)
                if target is None:
                    typed_ref_errors.append(f"{eid}.{key}={val} does not exist")
                elif target.get("entity_type") != expected_type:
                    typed_ref_errors.append(
                        f"{eid}.{key}={val} has type {target.get('entity_type')!r}, expected {expected_type!r}"
                    )
        created = attrs.get("created_at")
        updated = attrs.get("updated_at")
        if isinstance(created, str) and isinstance(updated, str) and updated < created:
            timestamp_errors.append(f"{eid} updated_at ({updated}) precedes created_at ({created})")

    invariants = {
        "unique_entity_ids": dup_errors,
        "relationship_endpoints_exist": rel_errors,
        "typed_references_resolve": typed_ref_errors,
        "lifecycle_timestamps_coherent": timestamp_errors,
    }
    total = len(invariants)
    passed = sum(1 for errs in invariants.values() if not errs)
    return {
        "passed": passed,
        "total": total,
        "pass_rate": round(passed / total, 4) if total else 1.0,
        "failures": {k: v for k, v in invariants.items() if v},
    }
