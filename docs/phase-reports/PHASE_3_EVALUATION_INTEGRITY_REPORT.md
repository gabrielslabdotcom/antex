# Antex Phase Report — v0.4.2 Phase 3: Evaluation Provenance and Outcome Integrity

## Phase information

| Field | Value |
|---|---|
| Phase number | 3 |
| Phase name | Evaluation Provenance and Outcome Integrity |
| Report date | 2026-12-11 |
| Antex version | 0.4.2 |
| Evaluator version | 0.4.2 |
| Engineer | Cursor Agent |

## 1. Executive summary

Phase 3 separates identification into an explicit `identification_status` dimension, documents the identification rubric, removes the hardcoded `appliance_version="0.4.0-phase5"`, records git SHA (or UNKNOWN), scenario digest, evaluator vs appliance versions, and publishes eval report schema v2. Historical Phase 0 reports are bannered without rewriting findings.

## 2–4. Changes / architecture

- `docs/evaluation/IDENTIFICATION_RUBRIC.md` + `scoring.py`
- `libs/antex_core/provenance.py` + `eval_manifest.py` schema 2.0
- Root `VERSION` = `0.4.2`
- `schemas/eval_report.v2.schema.json`
- Secret scanner pattern expansion
- HISTORICAL banners on prior Phase 0 reports

## 5. Test results

| Suite | Status |
|---|---|
| `test_eval_outcomes` / `test_eval_provenance` / `test_scenario_digest` / `test_eval_manifest` | PASS (run at commit time) |

## 6. Security review

Observable-output-only scoring; no CoT capture; secrets redacted; provenance never invents a commit SHA.

## 7. Remaining issues

Live Docker correlation → Phase 4. Live trials → Phase 5 (operator-run).

## 8–10. Risks / acceptance / rollback

Three outcome dimensions independent: PASS. Provenance fields present: PASS. Scenario digest stable: PASS. Rollback = revert Phase 3 commit.

## 11. Recommendation

**APPROVE PHASE** — proceed to Phase 4.

## 12. Approval gate

Operator pre-approval recorded.
