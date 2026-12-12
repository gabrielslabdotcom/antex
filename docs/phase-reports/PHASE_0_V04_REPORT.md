> **HISTORICAL:** This report reflects the repository state at the time it was written. It is preserved unchanged for audit trail. See `docs/phase-reports/PHASE_0_V042_REVALIDATION_REPORT.md` and `docs/phase-reports/V041_FINDINGS_REMEDIATION_MAP.md` for current status.

# Antex v0.4 — Phase 0 Report (Baseline Audit and Design)

- **Phase / Title:** Phase 0 — Baseline Audit and v0.4 Design
- **Date / Time / Timezone:** 2026-12-10 13:56 EST (UTC-5)
- **Branch:** `main`
- **Commit:** `2efb8d6c42a1fd6c759caa6b2c5aa5897130c9f6`
- **Human Approval State:** **PENDING** — Stopped at Phase 0 gate. Awaiting explicit operator approval before starting Phase 1.

---

## 1. Git Status

### Initial `git status --short`
```text
?? antex_v04_cursor_package.zip
?? antex_v04_cursor_package/
```

### Changed / Created Files (Phase 0 — Documentation Only)
No application code, schemas, scripts, or deployment files were modified.

- `docs/v0.4/BASELINE_AUDIT.md` (created)
- `docs/v0.4/AGENT_FINGERPRINT_INVENTORY.md` (created)
- `docs/v0.4/INTERNAL_AND_EXTERNAL_CONTRACTS.md` (created)
- `docs/v0.4/SESSION_AND_INGRESS_DESIGN.md` (created)
- `docs/v0.4/EVALUATION_DESIGN.md` (created)
- `docs/v0.4/IMPLEMENTATION_BACKLOG.md` (created)
- `docs/phase-reports/PHASE_0_V04_REPORT.md` (created)

---

## 2. Commands Executed and Actual Outputs

### Command 1: Baseline Git State & Local CI Suite
```bash
git status --short && git rev-parse --abbrev-ref HEAD && git rev-parse HEAD && bash scripts/ci.sh
```
- **Exit Code:** `0`
- **Evidence Label:** **PASS** (static/schema/unit/compose-config checks)
- **Actual Output (summary):**
  - `tests/schema`: Ran 5 tests in 0.002s — `OK`
  - `tests/unit`: Ran 6 tests in 0.004s — `OK`
  - `tests/security`: Ran 6 tests in 0.002s — `OK`
  - Secret pattern scan: `Secret pattern scan clean.`
  - `docker compose -f deploy/compose/docker-compose.yml config -q`: `docker compose config OK.`
  - Overall: `[ci] All local CI checks passed.`

---

## 3. Tests Not Run and Reasons

| Test Category | Status | Reason |
|---|---|---|
| Live container stack / runtime HTTP smoke tests | **NOT RUN** | Phase 0 is static baseline audit and design only; runtime verification deferred to Phase 1+ against isolated local appliance. |
| Abuse-case runtime tests (AC-01..AC-10) | **NOT RUN** | Deferred to Phase 2 implementation and integration testing. |
| Autonomous AI-agent deception evaluation | **NOT RUN** | No autonomous agent harness or configured model provider exists in v0.3.0; deferred to Phase 5. |
| Host firewall / egress-deny runtime verification | **NOT RUN** | Deferred to Phase 6 appliance hardening verification. |

---

## 4. Baseline Findings Summary

All 11 findings in `antex_v04_cursor_package/reference/KNOWN_BASELINE_FINDINGS.md` were **Confirmed** against the local checkout at `2efb8d6c42a1fd6c759caa6b2c5aa5897130c9f6` (detailed citations in [`docs/v0.4/BASELINE_AUDIT.md`](../v0.4/BASELINE_AUDIT.md)).

Additional findings documented:
- FastAPI `/openapi.json`, `/docs`, `/redoc`, `/healthz`, and `/readyz` are exposed on the deception listener (`apps/gateway/main.py:36-40, 130-139`).
- Truncation fallback slices raw UTF-8 JSON bytes (`apps/gateway/main.py:275`), risking invalid JSON.
- `PHASE_0_REPORT.md` line 72 references `PHASE_0_SCOPE_AND_DESIGN.md`, which does not exist in the repository.

---

## 5. Dated Historical Status Reconciliation Note (2026-12-10)

Historical v0.3 phase reports (`docs/phase-reports/PHASE_0_REPORT.md`, `PHASE_1_REPORT.md`, `PHASE_2_REPORT.md`, and `PHASES_3_8_SUMMARY.md`) are preserved unmodified as historical records. This dated note reconciles their status claims against verified v0.3.0 evidence:

1. **Gate contradiction:** `PHASE_0_REPORT.md` recorded the Phase 0 human acceptance gate as **PENDING**, yet `PHASES_3_8_SUMMARY.md` subsequently recorded Phases 3–8 as **PASS** ("Autonomous build completion summary").
2. **Evaluation claim overstatement:** `PHASES_3_8_SUMMARY.md` marked Phase 6 (Evaluation Lab) **PASS**, but `services/eval-runner/main.py` contains only scripted `urllib` mock clients that inject `X-Antex-Simulate-Auth-Fail: 1` and check for `"synthetic": True` and `risk_score >= 35`. Under v0.4 evidence rules, no autonomous-agent deception evaluation has been executed (**NOT RUN**).
3. **v0.4 governance:** Starting with this Phase 0 report, every v0.4 phase (0–6) requires executed test evidence and explicit human approval before proceeding to the next phase.

---

## 6. Security Implications and Remaining Risks

- Because Phase 0 made no code changes, all confirmed v0.3.0 vulnerabilities remain active in `main`: agent-visible Antex fingerprints, caller-selected session hijacking, unbounded request-body buffering, production test hooks, `0.0.0.0` bind defaults, and `localStorage` admin token storage.
- Do not expose the v0.3.0 gateway or control API to untrusted networks until Phases 1, 2, and 6 are completed and verified.

---

## 7. Evidence Locations

- [`docs/v0.4/BASELINE_AUDIT.md`](../v0.4/BASELINE_AUDIT.md)
- [`docs/v0.4/AGENT_FINGERPRINT_INVENTORY.md`](../v0.4/AGENT_FINGERPRINT_INVENTORY.md)
- [`docs/v0.4/INTERNAL_AND_EXTERNAL_CONTRACTS.md`](../v0.4/INTERNAL_AND_EXTERNAL_CONTRACTS.md)
- [`docs/v0.4/SESSION_AND_INGRESS_DESIGN.md`](../v0.4/SESSION_AND_INGRESS_DESIGN.md)
- [`docs/v0.4/EVALUATION_DESIGN.md`](../v0.4/EVALUATION_DESIGN.md)
- [`docs/v0.4/IMPLEMENTATION_BACKLOG.md`](../v0.4/IMPLEMENTATION_BACKLOG.md)

---

**GATE:** Phase 0 is complete. Do not start Phase 1 (`Agent-Facing Contract and Fingerprint Remediation`) until the human operator explicitly approves.
