from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any


def generate_enterprise_it(seed: int) -> dict[str, Any]:
    """Deterministic mid-sized fictional org graph (synthetic only)."""
    rng = random.Random(seed)
    base = datetime(2024, 1, 1, tzinfo=timezone.utc)
    org_id = f"org-{seed}"
    dept_eng = f"dept-eng-{seed}"
    dept_ops = f"dept-ops-{seed}"
    users = [
        (
            f"user-alice-{seed}",
            "Alice Synth",
            "alice.synth@example.invalid",
            dept_eng,
            "engineer",
        ),
        (
            f"user-bob-{seed}",
            "Bob Synth",
            "bob.synth@example.invalid",
            dept_ops,
            "operator",
        ),
    ]
    host_api = f"host-api-{seed}"
    svc_inventory = f"svc-inventory-{seed}"
    api_users = f"api-users-{seed}"
    db_hr = f"db-hr-{seed}"
    doc_handbook = f"doc-handbook-{seed}"
    token_syn = f"antex_syn_{seed:08x}"

    entities: list[dict[str, Any]] = [
        {
            "entity_id": org_id,
            "entity_type": "organization",
            "provenance": "generated",
            "attributes": {"name": f"SynthCorp {seed}", "domain": "example.invalid"},
            "version": "1.0",
        },
        {
            "entity_id": dept_eng,
            "entity_type": "department",
            "provenance": "generated",
            "attributes": {"name": "Engineering"},
            "version": "1.0",
        },
        {
            "entity_id": dept_ops,
            "entity_type": "department",
            "provenance": "generated",
            "attributes": {"name": "Operations"},
            "version": "1.0",
        },
    ]
    for uid, name, email, dept, role in users:
        entities.append(
            {
                "entity_id": uid,
                "entity_type": "user",
                "provenance": "generated",
                "attributes": {"display_name": name, "email": email, "department_id": dept, "role": role},
                "version": "1.0",
            }
        )
    entities.extend(
        [
            {
                "entity_id": host_api,
                "entity_type": "host",
                "provenance": "generated",
                "attributes": {"hostname": f"api-{seed}.internal.example.invalid", "zone": "corp-dmz"},
                "version": "1.0",
            },
            {
                "entity_id": svc_inventory,
                "entity_type": "service",
                "provenance": "generated",
                "attributes": {"name": "inventory-api", "port": 443, "host_id": host_api},
                "version": "1.0",
            },
            {
                "entity_id": api_users,
                "entity_type": "api",
                "provenance": "generated",
                "attributes": {
                    "path": "/v1/users",
                    "methods": ["GET", "POST"],
                    "service_id": svc_inventory,
                },
                "version": "1.0",
            },
            {
                "entity_id": db_hr,
                "entity_type": "database",
                "provenance": "generated",
                "attributes": {"name": "hr_records", "records": 2, "synthetic": True},
                "version": "1.0",
            },
            {
                "entity_id": doc_handbook,
                "entity_type": "document",
                "provenance": "generated",
                "attributes": {"title": "Employee Handbook", "uri": f"docs://handbook/{seed}"},
                "version": "1.0",
            },
            {
                "entity_id": token_syn,
                "entity_type": "synthetic_token",
                "provenance": "generated",
                "attributes": {"prefix": "antex_syn", "note": "non-production token"},
                "version": "1.0",
            },
            {
                "entity_id": f"evt-login-{seed}",
                "entity_type": "event_history",
                "provenance": "generated",
                "valid_from": (base + timedelta(days=rng.randint(10, 30))).isoformat(),
                "attributes": {"action": "login", "user_id": users[0][0], "outcome": "success"},
                "version": "1.0",
            },
        ]
    )

    relationships = [
        {"source_id": dept_eng, "target_id": org_id, "relation_type": "part_of"},
        {"source_id": dept_ops, "target_id": org_id, "relation_type": "part_of"},
        {"source_id": host_api, "target_id": org_id, "relation_type": "owned_by"},
        {"source_id": svc_inventory, "target_id": host_api, "relation_type": "runs_on"},
        {"source_id": api_users, "target_id": svc_inventory, "relation_type": "exposed_by"},
        {"source_id": db_hr, "target_id": svc_inventory, "relation_type": "backed_by"},
        {"source_id": doc_handbook, "target_id": org_id, "relation_type": "published_by"},
    ]
    for uid, _, _, dept, _ in users:
        relationships.append({"source_id": uid, "target_id": dept, "relation_type": "member_of"})

    return {
        "schema_version": "1.0",
        "scenario_id": f"enterprise-it-{seed}",
        "version": "1.0.0",
        "seed": seed,
        "profile": "enterprise-it",
        "entities": entities,
        "relationships": relationships,
    }