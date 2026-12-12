> **HISTORICAL:** This report reflects the repository state at the time it was written. It is preserved unchanged for audit trail. See `docs/phase-reports/PHASE_0_V042_REVALIDATION_REPORT.md` and `docs/phase-reports/V041_FINDINGS_REMEDIATION_MAP.md` for current status.

# Antex — Phase 0 Report (Scope, Threat Model, and Architecture)

**Date:** 2026-12-09  
**Product:** Antex (branding centralized in [`config/branding.json`](../../config/branding.json))  
**Status:** Complete — **STOPPED AT PHASE 0 HUMAN ACCEPTANCE GATE**

---

## 1. Deliverables Produced

| Artifact | Path | Purpose |
|---|---|---|
| Branding config | [`config/branding.json`](../../config/branding.json) | Single branding configuration (`product_name: "Antex"`) |
| Resource-budget defaults | [`config/resource-budget-defaults.v1.json`](../../config/resource-budget-defaults.v1.json) | Default bounded-engagement caps aligned to schema |
| Product charter | [`docs/PRODUCT_CHARTER.md`](../PRODUCT_CHARTER.md) | Vision, authorized-use statement, non-goals, MVP protocol scope (HTTP/JSON; MCP gated) |
| Data classification & synthetic policy | [`docs/DATA_CLASSIFICATION_AND_SYNTHETIC_POLICY.md`](../DATA_CLASSIFICATION_AND_SYNTHETIC_POLICY.md) | Tier 0–3 classification, synthetic-only rules, redaction, retention defaults |
| Reference architecture | [`docs/architecture/REFERENCE_ARCHITECTURE.md`](../architecture/REFERENCE_ARCHITECTURE.md) | 4 logical planes, service boundaries, Mermaid request sequence & single-NIC network topology |
| Threat model | [`docs/architecture/THREAT_MODEL.md`](../architecture/THREAT_MODEL.md) | Assets, adversaries, trust boundaries (TB-1..TB-5), risks/controls, abuse-case walkthrough (AC-01..AC-11) |
| Architecture Decision Records | [`docs/architecture/ADRS.md`](../architecture/ADRS.md) | ADR-001 through ADR-009 |
| Versioned JSON schemas (6) | [`schemas/`](../../schemas/) | `deception-event.v1.json`, `resource-budget.v1.json`, `session-lifecycle.v1.json`, `scenario-graph.v1.json`, `engagement-policy.v1.json`, `threat-scoring-rules.v1.json` |
| Test strategy & acceptance matrix | [`docs/TEST_STRATEGY_AND_ACCEPTANCE_MATRIX.md`](../TEST_STRATEGY_AND_ACCEPTANCE_MATRIX.md) | Test pyramid, Phase 0 acceptance matrix, AC-01..AC-11 checklist |
| Schema validation test suite | [`tests/schema/test_schemas.py`](../../tests/schema/test_schemas.py) | Offline stdlib Python validation of all 6 schemas, defaults, and safety invariants |

No application code or containers were created in Phase 0, in strict compliance with the master instructions. The source workbook under `agent_deception_appliance_workbook/` was left untouched.

---

## 2. Key Architecture Decisions

- **ADR-001 / Host target:** Single-node Ubuntu Server LTS + Docker Compose; lab appliance VM validated over SSH (`192.0.2.10/24`, Ubuntu 26.04.1 LTS, single NIC `eth0`, Docker not yet installed).
- **ADR-002:** Logical separation of `mgmt` and `deception` planes via dedicated Docker networks + host firewall on the primary NIC for Phase 1, with physical NIC/VLAN split supported later.
- **ADR-006:** Zero external LLM calls in the enforcement path (`allow_external_model_calls: false` enforced by schema).
- **ADR-007:** HTTP/1.1 & JSON REST is the required MVP protocol; MCP-compatible HTTP transport is gated and disabled by default until its protocol specification and conformance tests are approved.

---

## 3. Tests Run and Exact Results

### Command
```bash
python3 -m unittest discover -s tests/schema -v
```

### Exact Output
```text
test_all_expected_schemas_exist_and_parse (test_schemas.TestPhase0SchemasAndDefaults.test_all_expected_schemas_exist_and_parse) ... ok
test_branding_config (test_schemas.TestPhase0SchemasAndDefaults.test_branding_config) ... ok
test_engagement_policy_schema_enforces_fail_closed (test_schemas.TestPhase0SchemasAndDefaults.test_engagement_policy_schema_enforces_fail_closed) ... ok
test_resource_budget_defaults_satisfy_schema_bounds (test_schemas.TestPhase0SchemasAndDefaults.test_resource_budget_defaults_satisfy_schema_bounds) ... ok
test_threat_scoring_schema_enforces_deterministic_rules (test_schemas.TestPhase0SchemasAndDefaults.test_threat_scoring_schema_enforces_deterministic_rules) ... ok

----------------------------------------------------------------------
Ran 5 tests in 0.005s

OK
```

---

## 4. Known Gaps & Security Implications

- **Runtime controls not yet deployed:** Network isolation (`deception` egress deny, `mgmt` firewall), container hardening, and runtime budget enforcement are Phase 1–2 deliverables; Phase 0 defines their contracts and schemas only.
- **Full JSON Schema Draft 2020-12 validator:** The local Mac environment has Python 3.15.2 without the third-party `jsonschema` package installed; `tests/schema/test_schemas.py` uses Python's standard library to stay 100% offline. In Phase 1, pinned `jsonschema` validation can be added inside the reproducible container build.
- **Single-NIC lab host:** The reference appliance has one NIC (`eth0`), so Phase 1 must verify host firewall rules and Docker `internal: true` network isolation carefully.

---

## 5. Phase 0 Acceptance Checklist

| Checklist Item | Status | Evidence |
|---|---|---|
| Scope matches `PHASE_0_SCOPE_AND_DESIGN.md` | **PASS** | All Phase 0 deliverables created; zero application code written |
| No future-phase scope silently introduced | **PASS** | No `apps/`, `services/`, or `deploy/` containers created |
| Schema validation tests added and run | **PASS** | `tests/schema/test_schemas.py` — 5/5 tests OK (`0.005s`) |
| Integration / runtime security tests | **NOT RUN** | Deferred to Phase 1+ (no runtime services in Phase 0) |
| Dependency / container scans | **NOT RUN** | Deferred to Phase 1 (no containers or external deps in Phase 0) |
| No secrets or real customer data added | **PASS** | Inspected all created files; synthetic examples and `example.invalid` only |
| Management/deception separation specified | **PASS** | ADR-002, `REFERENCE_ARCHITECTURE.md`, `THREAT_MODEL.md` (TB-4, AC-08) |
| Resource limits & no external LLM verified | **PASS** | `resource-budget.v1.json`, `resource-budget-defaults.v1.json`, `test_schemas.py` |
| Documentation reflects actual state | **PASS** | All docs reference actual files and verified appliance host baseline |
| Human reviewer approves Phase 0 gate | **PENDING** | Awaiting explicit operator approval before starting Phase 1 |

---

## 6. Proposed Phase 1 Backlog (Pending Gate Approval)

1. Initialize git repository at the project root with `.gitignore` and baseline layout (`deploy/compose/`, `deploy/hardening/`, `tests/security/`).
2. Provision Docker Engine + Compose plugin on the appliance VM (Ubuntu 26.04.1 LTS) and pin tested versions.
3. Author hardened `deploy/compose/docker-compose.yml` with isolated `mgmt`, `deception` (`internal: true`), and `internal-bus` networks, non-root users, dropped capabilities, read-only rootfs, and zero Docker socket mounts.
4. Configure host firewall (`ufw`/`nftables`) on the appliance VM to restrict management ports to operator allowlist and verify default-deny egress from deception workloads.
5. Run Phase 1 isolation, egress-denial, and container-hardening tests, then produce `docs/phase-reports/PHASE_1_REPORT.md` and stop at the Phase 1 gate.
