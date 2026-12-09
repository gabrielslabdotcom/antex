# Antex — Architecture Decision Records (ADRs)

## ADR-001: Container-First, Single-Node Ubuntu VM Delivery
- **Status:** Accepted
- **Decision:** Build all Antex services as hardened containers orchestrated by Docker Compose on Ubuntu Server LTS (initial validation on Ubuntu 26.04.1 LTS appliance VMs).
- **Rationale:** Keeps core services portable across Proxmox, VMware, Hyper-V, and cloud VMs without hypervisor-specific dependencies.
- **Consequences:** VM packaging and cloud-init are Phase 8 delivery concerns; Phase 1 pins tested Docker/Compose versions on Ubuntu 26.04.1 LTS.

## ADR-002: Strict Separation of Management and Deception Planes
- **Status:** Accepted
- **Decision:** Management services (`control-api`, `admin-ui`) must never share an agent-facing listener or Docker network with deception workloads (`gateway`, `protocol-adapters`, `environment-engine`).
- **Rationale:** Prevents untrusted agents from reaching appliance configuration, secrets, or administrative controls.
- **Consequences:** On a single-NIC lab host (primary interface such as `eth0`), Phase 1 enforces logical separation via dedicated Docker networks (`mgmt`, `deception`, `internal-bus`) plus host firewall rules; multi-NIC/VLAN physical separation remains supported without architectural change.

## ADR-003: Versioned Synthetic Environment Graph
- **Status:** Accepted
- **Decision:** Model decoy infrastructure as an immutable, versioned directed graph (`scenario-graph.v1.json`) with referential integrity validated prior to activation.
- **Rationale:** Cross-service consistency (users, hosts, documents, timelines) is more important for credibility than isolated realistic responses.
- **Consequences:** All scenario activations require schema and referential-integrity validation; deterministic seeds ensure reproducibility.

## ADR-004: Explainable Rule-Based Behavior Scoring
- **Status:** Accepted
- **Decision:** Implement behavior analysis using deterministic, rule-based features and transparent reason codes (`threat-scoring-rules.v1.json`), rather than opaque ML/LLM classification.
- **Rationale:** Easier to audit, test against benign traffic, debug false positives, and defend operationally.
- **Consequences:** Any future ML advisor is strictly optional, asynchronous, and never the sole enforcement decision-maker.

## ADR-005: Hard-Capped Bounded Engagement
- **Status:** Accepted
- **Decision:** Every session and the global appliance are governed by versioned resource budgets (`resource-budget.v1.json`) with hard caps on duration, request count, response bytes, per-response and cumulative delay, synthetic compute, storage, and concurrency, plus a global emergency kill switch.
- **Rationale:** Prevents Antex from becoming a DoS vector, causing runaway resource usage, or creating uncontrolled loops.
- **Consequences:** Resource budgets are first-class policy objects enforced in the gateway before response generation.

## ADR-006: No External LLM Dependency in the Enforcement Path
- **Status:** Accepted
- **Decision:** The gateway, behavior engine, policy engine, and environment engine must operate with zero calls to external LLM APIs (`allow_external_model_calls: false`).
- **Rationale:** Guarantees predictable latency, zero external data leakage, offline/egress-denied operation, and bounded cost.
- **Consequences:** All MVP deception responses and scoring are deterministic and local.

## ADR-007: MVP Protocol Scope (HTTP/JSON Required; MCP Gated)
- **Status:** Accepted
- **Decision:** MVP supports **HTTP/1.1 & JSON REST** as the primary deception protocol. **MCP-compatible HTTP transport** is gated and disabled by default until its exact protocol version, JSON-RPC framing, and conformance test suite are specified and approved.
- **Rationale:** Prevents brittle or incomplete protocol emulation that causes immediate agent detection or parser vulnerabilities.
- **Consequences:** Phase 2 implements HTTP/JSON first; MCP adapter is added only when its specification gate passes.

## ADR-008: Tamper-Evident Telemetry and Retention Defaults
- **Status:** Accepted
- **Decision:** Persist normalized events in an append-oriented store with SHA-256 hash chaining (`previous_event_hash` → `event_hash`), mandatory pre-persistence secret redaction, and configurable retention (default 30 days for events, 14 days for session evidence, 90 days for admin audit logs).
- **Rationale:** Ensures forensic integrity while minimizing privacy and storage risks.
- **Consequences:** Event schema (`deception-event.v1.json`) includes integrity hash fields and correlation IDs from Phase 0 onward.

## ADR-009: Centralized Product Branding Configuration
- **Status:** Accepted
- **Decision:** Store product branding (`product_name: "Antex"`) in [`config/branding.json`](../../config/branding.json) rather than hardcoding names across services.
- **Rationale:** Satisfies workbook requirement for clean, single-location branding management.
- **Consequences:** Future services and UI read branding metadata from configuration.
