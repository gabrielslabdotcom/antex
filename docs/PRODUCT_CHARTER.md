# Antex — Product Charter

## 1. Vision

**Antex** is an independently deployable defensive virtual deception appliance that exposes believable, internally consistent synthetic infrastructure to suspicious AI-driven agents and automated clients, observes their behavior, safely influences interaction patterns within hard resource budgets, and produces tamper-evident threat intelligence.

> Core principle: **Antex must behave like believable infrastructure, not infrastructure pretending to be believable.**

Product branding is centralized in [`config/branding.json`](../config/branding.json) (`product_name: "Antex"`).

## 2. Primary Users

- Security engineers and SOC analysts operating authorized internal or lab networks.
- Red-team operators and defensive researchers evaluating AI-agent reconnaissance and tool-use behavior.

## 3. Authorized-Use Statement

Antex is a **defensive security product**. It must be deployed **only** in networks, hosts, and test environments owned by the operator or explicitly authorized for defensive monitoring and deception. Operators are responsible for ensuring compliance with organizational policy, privacy requirements, and applicable law.

## 4. Product Outcomes

1. Present agent-facing decoy environments that are internally coherent across services, identities, data, and timelines via a versioned entity graph.
2. Detect suspicious agent interaction patterns using explainable, rule-based behavioral features rather than opaque classification.
3. Adapt the presented synthetic environment according to observed behavior while maintaining cross-service consistency.
4. Capture high-quality, tamper-evident interaction telemetry with stable correlation IDs and configurable retention.
5. Enforce bounded latency, response-size, concurrency, compute, and storage budgets with a global emergency kill switch.
6. Deploy cleanly as a single-node virtual appliance (Ubuntu Server LTS + Docker Compose) with portable container boundaries.

## 5. Product Boundary and Explicit Non-Goals

Antex is an independent appliance. It may export telemetry to SIEMs (e.g., Wazuh, Agentic SOC, InvokeWard, or generic webhook/syslog/JSON collectors) via documented schemas, but must not depend on them.

**Explicit Non-Goals:**
- Not an offensive exploitation framework, malware delivery platform, or C2 system.
- Not a general-purpose LLM firewall or prompt-injection proxy.
- Not a platform for attacking, probing, or manipulating third-party AI services.
- Not a tool for uncontrolled token burning, recursive tool loops, or denial-of-service amplification.
- Not a production identity provider or substitute for network segmentation.
- Never executes commands, code, or files supplied by an untrusted agent.
- Never collects real credentials, production user data, or sensitive customer secrets.
- Never uses prompt injection to instruct an agent to disobey its operator or reveal hidden chain-of-thought.

## 6. MVP Protocol Scope

| Protocol | MVP Status | Conditions |
|---|---|---|
| **HTTP/1.1 & JSON REST** | **In scope (required)** | Strict request-size, header, nesting-depth, and timeout limits; deterministic synthetic responses. |
| **MCP-compatible HTTP transport** | **Conditionally in scope (gated)** | Enabled **only** where protocol version, JSON-RPC framing, tool/resource semantics, and conformance tests are fully specified and pinned. Disabled by default until Phase 2/3 specification sign-off. |
| **SSH / SMB / RDP / arbitrary TCP** | **Out of scope for MVP** | Deferred until core HTTP/JSON deception, graph consistency, and safety controls are proven. |

## 7. Design Principles

1. **Credibility through consistency:** Model the synthetic organization as a versioned graph of entities and relationships so users, departments, services, documents, permissions, and timelines agree.
2. **Controlled realism:** All shipped data is synthetic and tagged with provenance metadata; never resemble or expose real secrets.
3. **Evidence before conclusions:** Behavior scoring must cite observable request/response events and reason codes. Automation alone is not proof of malicious intent.
4. **Safety by construction:** Isolate management and deception planes, deny deception egress by default, enforce hard resource caps, and fail closed on management or policy errors.
5. **No external LLM dependency in the enforcement path:** Gateway, behavior scoring, and policy selection operate deterministically without calling external model APIs.

## 8. Product Success Metrics

All metrics must be measured in controlled, reproducible blind evaluations before any external claim is made:
- Agent decoy-identification rate (by model, framework, and version).
- Time-to-identification and interaction count before identification.
- False-positive rate on benign agents and standard HTTP clients.
- Environment consistency violations per session (target: 0).
- Median and p95 response latency within configured budgets.
- CPU, memory, storage, and network utilization under hard caps.
- Event loss rate (target: 0%) and hash-chain integrity verification rate (target: 100%).
