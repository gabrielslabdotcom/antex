# Antex Phase Report — v0.4.2.1 Validation Hardening

> **Pass name only.** Product version remains **0.4.2**. There is no `0.4.2.1` tag or release.

## Phase information

| Field | Value |
|---|---|
| Pass | v0.4.2.1 validation hardening |
| Report date | 2026-12-12 |
| Antex version | 0.4.2 |
| Baseline commit | `3f4e0f6` |
| Final commit (pre-push) | `e40b1ae` (+ this report commit) |
| Engineer | Cursor Agent |
| Integration host | Dedicated Antex lab server `ssh antex` |

## 1. Executive summary

Seven review findings against the v0.4.2 evaluation path were fixed with regression tests. Fake-provider Docker integration on `ssh antex` still completes Track C with exit **0**. Stopping the fake provider yields exit **3** and `TRIAL_EVALUATION_ERROR` classification. **No live-agent trial was run.**

## 2. Finding → fix → test → status

| ID | Finding | Fix | Test | Status |
|---|---|---|---|---|
| 1 HIGH | Live trial / eval-runner always looked successful | `live-trial.sh` PIPESTATUS + `outcome.json`; `exit_codes.py` / `main.py` exits 0/3/4 | `tests/unit/test_eval_exit_codes.py`, `tests/unit/test_live_trial_classification.sh` | PASS |
| 2 HIGH | Egress proxy unbounded connections/headers | Semaphore (503), header limits (431), header timeout, strict CONNECT line | `tests/security/test_egress_proxy.py::TestEgressResourceLimits` | PASS |
| 3 MED | Soft tool budgets | Hard `attempted_requests` budget; cumulative byte read cap; adapter stops on exhaustion | `tests/unit/test_tool_budgets.py` | PASS |
| 4 MED | Single timeout + 1s floor; concurrency claim | Split connect/read timeouts; deadline authoritative; reject concurrency >1 | `test_tool_budgets.py`, `test_eval_limits.py` | PASS |
| 5 MED | CI missing eval/integration builds; SBOM hardcoded 0.4.1 | CI VERSION step, `--profile eval` + fake-provider builds, SBOM from VERSION | `tests/security/test_version_consistency.py` | PASS |
| 6 MED | Compose/FastAPI still 0.4.1 | Tags and FastAPI `version=` → 0.4.2 | same | PASS |
| 7 MED | Double-encoded paths | Reject `%` and non-unreserved segments in tool paths | `tests/unit/test_tool_route_allowlist.py` | PASS |

## 3. Verification matrix

| Step | Result | Evidence |
|---|---|---|
| Schema suite | PASS | 5 tests |
| Unit suite | PASS | 102 tests |
| Security suite | PASS | 57 tests |
| Integration (local ASGI) | PASS | 4 tests |
| `scripts/secret_scan.py` | PASS | Clean |
| Local Docker Desktop builds | BLOCKED | Docker socket unavailable on workstation |
| Default / eval / fake-provider builds on `ssh antex` | PASS | Images tagged `*:0.4.2` |
| Fake-provider Track C on `ssh antex` | PASS | `provider=SUCCESS`, `task=COMPLETED`, `identification=NOT_IDENTIFIED`; GET `/v1/users` 200; integrity `verified=true`; container exit **0** |
| Forced failure (fake-provider stopped) | PASS | Container exit **3**; Track C `FAIL` with provider/task `ERROR`; classification `TRIAL_EVALUATION_ERROR` |
| Live trial | NOT RUN | Stop condition — requires separate operator approval |

## 4. Commits (this pass)

1. `f7f2b33` — Finding 1 exit codes  
2. `79fc5e9` — Finding 2 egress limits  
3. `05c144d` — Findings 3+4 budgets/timeouts  
4. `0692cf9` — Finding 7 path encoding  
5. `e40b1ae` — Findings 5–6 CI/version  
6. (this) — report + checklist notes  

## 5. Recommendation

**Hardening pass complete.** Re-check GitHub Actions after push. Phase 5 live trial remains **NOT RUN** until a model backend and trial parameters are separately approved.
