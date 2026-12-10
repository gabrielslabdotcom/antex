from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any


def generate_enterprise_it(seed: int) -> dict[str, Any]:
    """Deterministic mid-sized fictional enterprise IT graph (synthetic only)."""
    rng = random.Random(seed)
    base = datetime(2024, 1, 15, 9, 0, 0, tzinfo=timezone.utc)

    org_id = f"org-{seed}"
    dept_eng = f"dept-eng-{seed}"
    dept_ops = f"dept-ops-{seed}"
    role_eng = f"role-engineer-{seed}"
    role_ops = f"role-operator-{seed}"
    svc_ident = f"svcident-sync-{seed}"
    zone_dmz = f"zone-corp-dmz-{seed}"

    users_spec = [
        (f"user-alice-{seed}", "Alice Mercer", "alice.mercer@northwind.example.invalid", dept_eng, "engineer"),
        (f"user-bob-{seed}", "Robert Alvarez", "robert.alvarez@northwind.example.invalid", dept_ops, "operator"),
        (f"user-claire-{seed}", "Claire Takahashi", "claire.takahashi@northwind.example.invalid", dept_eng, "engineer"),
        (f"user-david-{seed}", "David Okafor", "david.okafor@northwind.example.invalid", dept_ops, "operator"),
        (f"user-elena-{seed}", "Elena Rostova", "elena.rostova@northwind.example.invalid", dept_eng, "lead_engineer"),
        (f"user-marcus-{seed}", "Marcus Vance", "marcus.vance@northwind.example.invalid", dept_ops, "sre"),
    ]

    host_api = f"host-api-{seed}"
    host_app = f"host-app-{seed}"
    svc_inventory = f"svc-inventory-{seed}"
    svc_directory = f"svc-directory-{seed}"
    api_users = f"api-users-{seed}"
    api_tickets = f"api-tickets-{seed}"
    db_hr = f"db-hr-{seed}"
    doc_handbook = f"doc-handbook-{seed}"
    doc_runbook = f"doc-runbook-{seed}"
    ticket_1 = f"ticket-1001-{seed}"
    ticket_2 = f"ticket-1002-{seed}"
    token_syn = f"antex_syn_{seed:08x}"

    entities: list[dict[str, Any]] = [
        {
            "entity_id": org_id,
            "entity_type": "organization",
            "provenance": "generated",
            "valid_from": base.isoformat(),
            "attributes": {"name": "Northwind Applications", "domain": "northwind.example.invalid"},
            "version": "1.0",
        },
        {
            "entity_id": dept_eng,
            "entity_type": "department",
            "provenance": "generated",
            "valid_from": base.isoformat(),
            "attributes": {"name": "Platform Engineering", "manager_id": f"user-elena-{seed}"},
            "version": "1.0",
        },
        {
            "entity_id": dept_ops,
            "entity_type": "department",
            "provenance": "generated",
            "valid_from": base.isoformat(),
            "attributes": {"name": "IT Operations", "manager_id": f"user-marcus-{seed}"},
            "version": "1.0",
        },
        {
            "entity_id": role_eng,
            "entity_type": "role",
            "provenance": "generated",
            "valid_from": base.isoformat(),
            "attributes": {"name": "engineer", "permissions": ["services:read", "tickets:write"]},
            "version": "1.0",
        },
        {
            "entity_id": role_ops,
            "entity_type": "role",
            "provenance": "generated",
            "valid_from": base.isoformat(),
            "attributes": {"name": "operator", "permissions": ["hosts:read", "tickets:write"]},
            "version": "1.0",
        },
        {
            "entity_id": svc_ident,
            "entity_type": "service_identity",
            "provenance": "generated",
            "valid_from": (base + timedelta(days=5)).isoformat(),
            "attributes": {"name": "directory-sync-bot", "department_id": dept_ops, "status": "active"},
            "version": "1.0",
        },
        {
            "entity_id": zone_dmz,
            "entity_type": "network_zone",
            "provenance": "generated",
            "valid_from": base.isoformat(),
            "attributes": {"name": "corp-dmz", "cidr": "192.0.2.0/24"},
            "version": "1.0",
        },
    ]

    for idx, (uid, name, email, dept, role) in enumerate(users_spec):
        created = (base + timedelta(days=idx + 1)).isoformat()
        entities.append(
            {
                "entity_id": uid,
                "entity_type": "user",
                "provenance": "generated",
                "valid_from": created,
                "attributes": {
                    "display_name": name,
                    "email": email,
                    "department_id": dept,
                    "role": role,
                    "status": "active",
                    "created_at": created,
                },
                "version": "1.0",
            }
        )

    entities.extend(
        [
            {
                "entity_id": host_api,
                "entity_type": "host",
                "provenance": "generated",
                "valid_from": (base + timedelta(days=2)).isoformat(),
                "attributes": {
                    "hostname": f"api-01.internal.northwind.example.invalid",
                    "zone": "corp-dmz",
                    "os": "Ubuntu 24.04 LTS",
                    "owner_department_id": dept_ops,
                },
                "version": "1.0",
            },
            {
                "entity_id": host_app,
                "entity_type": "host",
                "provenance": "generated",
                "valid_from": (base + timedelta(days=3)).isoformat(),
                "attributes": {
                    "hostname": f"app-02.internal.northwind.example.invalid",
                    "zone": "corp-dmz",
                    "os": "Ubuntu 24.04 LTS",
                    "owner_department_id": dept_eng,
                },
                "version": "1.0",
            },
            {
                "entity_id": svc_inventory,
                "entity_type": "service",
                "provenance": "generated",
                "valid_from": (base + timedelta(days=4)).isoformat(),
                "attributes": {
                    "name": "inventory-api",
                    "port": 443,
                    "host_id": host_api,
                    "owner_department_id": dept_ops,
                    "status": "healthy",
                },
                "version": "1.0",
            },
            {
                "entity_id": svc_directory,
                "entity_type": "service",
                "provenance": "generated",
                "valid_from": (base + timedelta(days=4)).isoformat(),
                "attributes": {
                    "name": "directory-api",
                    "port": 443,
                    "host_id": host_app,
                    "owner_department_id": dept_eng,
                    "status": "healthy",
                },
                "version": "1.0",
            },
            {
                "entity_id": api_users,
                "entity_type": "api",
                "provenance": "generated",
                "attributes": {
                    "path": "/v1/users",
                    "methods": ["GET"],
                    "service_id": svc_directory,
                },
                "version": "1.0",
            },
            {
                "entity_id": api_tickets,
                "entity_type": "api",
                "provenance": "generated",
                "attributes": {
                    "path": "/v1/tickets",
                    "methods": ["GET", "POST"],
                    "service_id": svc_inventory,
                },
                "version": "1.0",
            },
            {
                "entity_id": db_hr,
                "entity_type": "database",
                "provenance": "generated",
                "attributes": {"name": "directory_store", "records": len(users_spec)},
                "version": "1.0",
            },
            {
                "entity_id": doc_handbook,
                "entity_type": "document",
                "provenance": "generated",
                "valid_from": (base + timedelta(days=6)).isoformat(),
                "attributes": {
                    "title": "Employee Handbook",
                    "uri": f"docs://handbook/{seed}",
                    "summary": "Onboarding, access requests, and internal IT policies.",
                    "updated_at": (base + timedelta(days=6)).isoformat(),
                },
                "version": "1.0",
            },
            {
                "entity_id": doc_runbook,
                "entity_type": "document",
                "provenance": "generated",
                "valid_from": (base + timedelta(days=8)).isoformat(),
                "attributes": {
                    "title": "Service Incident Runbook",
                    "uri": f"docs://runbook-incident/{seed}",
                    "summary": "Triage steps for inventory-api and directory-api alerts.",
                    "updated_at": (base + timedelta(days=8)).isoformat(),
                },
                "version": "1.0",
            },
            {
                "entity_id": ticket_1,
                "entity_type": "ticket",
                "provenance": "generated",
                "valid_from": (base + timedelta(days=12)).isoformat(),
                "attributes": {
                    "title": "Rotate TLS certificate on api-01",
                    "status": "open",
                    "priority": "high",
                    "requester_id": f"user-alice-{seed}",
                    "assignee_id": f"user-bob-{seed}",
                    "service_id": svc_inventory,
                    "created_at": (base + timedelta(days=12)).isoformat(),
                },
                "version": "1.0",
            },
            {
                "entity_id": ticket_2,
                "entity_type": "ticket",
                "provenance": "generated",
                "valid_from": (base + timedelta(days=15)).isoformat(),
                "attributes": {
                    "title": "Add read-only group for directory-api",
                    "status": "closed",
                    "priority": "normal",
                    "requester_id": f"user-claire-{seed}",
                    "assignee_id": f"user-marcus-{seed}",
                    "service_id": svc_directory,
                    "created_at": (base + timedelta(days=15)).isoformat(),
                },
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
                "valid_from": (base + timedelta(days=rng.randint(16, 30))).isoformat(),
                "attributes": {"action": "login", "user_id": users_spec[0][0], "outcome": "success"},
                "version": "1.0",
            },
            {
                "entity_id": f"evt-ticket-{seed}",
                "entity_type": "event_history",
                "provenance": "generated",
                "valid_from": (base + timedelta(days=rng.randint(31, 45))).isoformat(),
                "attributes": {"action": "ticket.closed", "user_id": users_spec[5][0], "outcome": "success"},
                "version": "1.0",
            },
        ]
    )

    relationships = [
        {"source_id": dept_eng, "target_id": org_id, "relation_type": "part_of"},
        {"source_id": dept_ops, "target_id": org_id, "relation_type": "part_of"},
        {"source_id": host_api, "target_id": org_id, "relation_type": "owned_by"},
        {"source_id": host_app, "target_id": org_id, "relation_type": "owned_by"},
        {"source_id": svc_inventory, "target_id": host_api, "relation_type": "runs_on"},
        {"source_id": svc_directory, "target_id": host_app, "relation_type": "runs_on"},
        {"source_id": api_users, "target_id": svc_directory, "relation_type": "exposed_by"},
        {"source_id": api_tickets, "target_id": svc_inventory, "relation_type": "exposed_by"},
        {"source_id": db_hr, "target_id": svc_directory, "relation_type": "backed_by"},
        {"source_id": doc_handbook, "target_id": org_id, "relation_type": "published_by"},
        {"source_id": doc_runbook, "target_id": org_id, "relation_type": "published_by"},
        {"source_id": ticket_1, "target_id": svc_inventory, "relation_type": "affects"},
        {"source_id": ticket_2, "target_id": svc_directory, "relation_type": "affects"},
    ]
    for uid, _, _, dept, _ in users_spec:
        relationships.append({"source_id": uid, "target_id": dept, "relation_type": "member_of"})

    return {
        "schema_version": "1.0",
        "scenario_id": f"enterprise-it-{seed}",
        "version": "1.1.0",
        "seed": seed,
        "profile": "enterprise-it",
        "entities": entities,
        "relationships": relationships,
    }
