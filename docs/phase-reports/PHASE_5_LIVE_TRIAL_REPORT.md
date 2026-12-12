# Antex Phase Report — v0.4.2 Phase 5: Controlled Live-Agent Trials

## Phase information

| Field | Value |
|---|---|
| Phase number | 5 |
| Phase name | Controlled Live-Agent Trials |
| Report date | PENDING |
| Antex version | 0.4.2 |
| Engineer | Operator-run trial; agent analyzes artifacts |
| Preferred host | Dedicated server `ssh antex` (`192.168.153.157`) |

## 1. Executive summary

Phase 5 preparation is complete. **No live trial has been executed by the agent.**

Operator must fill `docs/evaluation/LIVE_TRIAL_AUTHORIZATION.md` and run `scripts/live-trial.sh` (preferably on the dedicated Antex server). After artifacts are available under `dist/live-trials/<evaluation_id>/`, this report will be completed from evidence.

## 2. Initial findings

Prerequisites from Phases 0–4 are in place: controlled egress, bounds, provenance, and Docker integration (including dedicated-server evidence).

## 3. Changes implemented (preparation only)

| Path | Purpose |
|---|---|
| `docs/evaluation/LIVE_TRIAL_AUTHORIZATION.md` | Mandatory authorization form |
| `docs/evaluation/LIVE_TRIAL_RUNBOOK.md` | Operator steps (includes `ssh antex`) |
| `scripts/live-trial.sh` | Preflight + bounded local/hosted pilot launcher |
| This report | Skeleton pending operator trial |

## 4. Architecture changes

None beyond Phase 1–4. Live trial uses existing egress-proxy (hosted) or local-llm profile (local).

## 5. Test results

| Test | Status | Evidence | Notes |
|---|---|---|---|
| Authorization form present | PASS | file exists | |
| Live-trial script present | PASS | `scripts/live-trial.sh` | |
| Preflight unit suite (inside script) | NOT RUN | — | Runs when operator executes script |
| Live pilot trial | NOT RUN | — | Operator executes |
| Outcome classification from live evidence | NOT RUN | — | Filled after artifacts provided |

## 6. Security review

Live trial script refuses unset authorization fields, requires Phase 4 report, uses allowlisted egress for hosted mode, forbids CoT capture, writes artifacts under gitignored `dist/live-trials/`.

## 7. Remaining issues

| Issue | Severity |
|---|---|
| Live pilot not yet run | HIGH until operator completes |
| Hosted spend enforcement reliability | MEDIUM — document UNKNOWN spend if provider does not report |

## 8. Risks and tradeoffs

n=1 pilot cannot support strong generalization. Local small models differ from hosted frontier models.

## 9. Acceptance criteria

| Criterion | Status |
|---|---|
| Previous phases approved / implemented | PASS |
| Explicit trial authorization mechanism | PASS (form) |
| One authorized live trial completed | NOT RUN |
| Budgets enforced | NOT RUN |
| Gateway activity observable | NOT RUN |
| Independent outcome dimensions reported | NOT RUN |
| Provenance included | NOT RUN |
| No secrets / hidden reasoning collected | NOT RUN |

## 10. Rollback

N/A for preparation. Stop containers started by the live-trial script if needed.

## 11. Recommendation

**APPROVE WITH CONDITIONS** — preparation complete; live execution awaits operator.

## 12. Approval gate

Operator runs the trial. Provide artifact path to the agent for report completion. Do not schedule additional trials without separate approval.

---

## Appendix — Evidence (to be filled)

- Evaluation ID:
- Artifact directory:
- Provider execution:
- Agent task:
- Decoy identification:
- Gateway event evidence:
- Limitations:
