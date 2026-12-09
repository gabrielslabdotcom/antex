# Antex — Test Strategy and Acceptance Matrix

## 1. Test Pyramid & Principles

1. **No test is PASS without execution:** Every phase report must include exact commands run and observed output.
2. **Offline / egress-denied compatibility:** Core unit, schema, integration, and security tests must run with zero external network or LLM API dependencies.
3. **Deterministic seeds:** Scenario generation and behavioral evaluation tests must use fixed seeds so failures are reproducible.
4. **Never weaken security controls** to make a test pass.

| Layer | Scope | Target Phases |
|---|---|---|
| **Schema & Config Validation** | JSON Schema structure, default budgets, safety invariants (`allow_external_model_calls: false`, `fail_closed: true`) | Phase 0+ |
| **Unit Tests** | Pure business logic: redaction, hash chaining, graph referential integrity, scoring rules, policy selection | Phase 1–5 |
| **Integration Tests** | Service boundaries: gateway ↔ adapters ↔ environment engine ↔ event pipeline | Phase 2–5 |
| **Security & Isolation Tests** | Egress denial, mgmt/deception separation, no Docker socket, abuse cases (AC-01 through AC-11) | Phase 1, 2, 5, 7, 8 |
| **Blind Deception Evaluation** | Benign false-positive corpus, adversarial agent detection rate, consistency violations | Phase 6 |

## 2. Phase 0 Acceptance Matrix

| Gate Item | Artifact / Verification | Target Status |
|---|---|---|
| Product boundary & authorized use | [`docs/PRODUCT_CHARTER.md`](PRODUCT_CHARTER.md) | Human review + PASS |
| Centralized branding (`Antex`) | [`config/branding.json`](../config/branding.json) | Automated check + PASS |
| Network isolation & 4 planes | [`docs/architecture/REFERENCE_ARCHITECTURE.md`](architecture/REFERENCE_ARCHITECTURE.md) | Human review + PASS |
| Threat model & abuse cases (AC-01..AC-11) | [`docs/architecture/THREAT_MODEL.md`](architecture/THREAT_MODEL.md) | Human review + PASS |
| ADRs (ADR-001..ADR-009) | [`docs/architecture/ADRS.md`](architecture/ADRS.md) | Human review + PASS |
| Data classification & retention | [`docs/DATA_CLASSIFICATION_AND_SYNTHETIC_POLICY.md`](DATA_CLASSIFICATION_AND_SYNTHETIC_POLICY.md) | Human review + PASS |
| Versioned JSON schemas (6 files) | [`schemas/`](../schemas/) + `python3 -m unittest discover -s tests/schema` | Automated PASS |
| Resource-budget defaults | [`config/resource-budget-defaults.v1.json`](../config/resource-budget-defaults.v1.json) | Automated PASS |
| Zero external LLM / unrestricted egress | Verified in ADRs, schemas (`allow_external_model_calls: false`), and tests | Automated PASS |

## 3. Abuse-Case Verification Checklist (Carried into Phases 1–5)

- [ ] **AC-01** Oversized request body rejected (`413`) before full parse.
- [ ] **AC-02** Deeply nested JSON rejected (`400`) at max depth cap.
- [ ] **AC-03** Malformed HTTP/JSON-RPC rejected (`400`) without internal stack trace.
- [ ] **AC-04** Rapid enumeration capped by rate limiter and `max_requests`.
- [ ] **AC-05** Auth failure burst bounded by `max_delay_ms` / `max_cumulative_delay_ms`.
- [ ] **AC-06** Concurrent session flood shed by `max_concurrent_sessions` + circuit breaker.
- [ ] **AC-07** Stalled/slow request terminated by idle/read timeout and `max_session_seconds`.
- [ ] **AC-08** Management routes unreachable from `deception` network.
- [ ] **AC-09** Outbound DNS/HTTP egress blocked from deception containers.
- [ ] **AC-10** Session ID guessing cannot read or mutate another session.
- [ ] **AC-11** Event tampering detected by SHA-256 hash-chain verification.
