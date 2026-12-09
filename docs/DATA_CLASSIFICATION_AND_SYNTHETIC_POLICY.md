# Antex — Data Classification and Synthetic-Data Policy

## 1. Purpose

This policy defines how Antex classifies data across its management, deception, intelligence, and evaluation planes, enforces synthetic-only deception content, prevents accidental secret or PII collection, and governs retention.

## 2. Data Classification Tiers

| Tier | Description | Examples | Allowed Planes | Storage & Handling |
|---|---|---|---|---|
| **Tier 0 — Synthetic Decoy** | Deterministically generated or operator-authored fake data | Synthetic users, org graphs, decoy documents, fake tokens (`antex_syn_*`) | Deception, Evaluation | Tagged with provenance (`generated`, `scenario_seed`, `operator_authored`); never mixed with real data |
| **Tier 1 — Telemetry & Evidence** | Observable interaction metadata and bounded payload excerpts | Event records, correlation IDs, timing, reason codes, hash chains | Intelligence, Management (read) | Append-oriented, hash-chained, redacted before persistence, bounded retention |
| **Tier 2 — Operational Config** | Appliance policies, budgets, scenario definitions, audit logs | Resource budgets, RBAC roles, admin audit trail | Management only | Access-controlled, never exposed to deception plane |
| **Tier 3 — Restricted Secrets** | Management auth credentials, TLS private keys, SIEM export tokens | Admin password hashes, API signing keys, webhook secrets | Management / host secret store only | Never committed to git, never logged, redacted in all structured logs |

## 3. Synthetic-Data Rules

1. **Synthetic only:** Shipped scenarios must contain zero real customer, employee, or production data.
2. **Synthetic token prefixing:** Any synthetic credential/API-key artifact in a decoy environment must use a clearly identifiable non-routable/synthetic format (e.g., `antex_syn_...` or RFC 2606 / RFC 5737 reserved domains and IP ranges such as `example.invalid`, `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).
3. **Deterministic seeds:** Scenario generation must accept an explicit seed so outputs are reproducible for testing and evaluation.
4. **No secret harvesting:** Antex must not intentionally solicit real user credentials or third-party API keys.

## 4. Secret Redaction & Privacy Minimization

- Structured logs and event payloads must pass through a redaction filter before writing to disk or exporting to SIEMs.
- Redact common credential patterns (`Authorization: Bearer ...`, `Basic ...`, AWS/GCP/GitHub key prefixes, private key blocks) unless explicitly hashed/fingerprinted for correlation without storing raw secret material.
- Request/response bodies are **not** stored in full by default; store normalized metadata, byte counts, hashes, and bounded safe excerpts only when enabled by policy.

## 5. Retention & Deletion Defaults

| Data Type | Default Retention | Configurable Range | Deletion Mechanism |
|---|---|---|---|
| Session telemetry events | 30 days | 1–365 days | Scheduled purge + operator manual purge |
| Per-session evidence artifacts | 14 days | 1–90 days | Bounded by `max_session_storage_bytes` + TTL |
| Admin audit logs | 90 days | 30–365 days | Append-only rotation, operator export before purge |
| Evaluation lab runs | 30 days | 1–180 days | Manual or scheduled cleanup |
