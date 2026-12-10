# Antex v0.4 — Phase 5 Report (Blind AI-Agent Deception Evaluation)

**Status:** COMPLETE — Ready for human review / Phase 6 approval gate  
**Baseline commit:** `2efb8d6c42a1fd6c759caa6b2c5aa5897130c9f6`  
**Autonomous AI-Agent Evaluation:** **NOT RUN** (no authorized provider configured in local CI; scripted regression and harness unit tests executed)

---

## 1. Scope Implemented

1. **Protocol & Interface Documentation:**
   - Added `docs/v0.4/EVALUATION_PROTOCOL.md` (Tracks A/B/C, honesty rules, budgets, evidence labels, metrics, limitations).
   - Added `docs/v0.4/AGENT_ADAPTER_INTERFACE.md` (`AgentAdapter` protocol, `AdapterCapabilities`, `TrialResult`, provider env config).

2. **Versioned Result Schemas:**
   - Added `schemas/evaluation-manifest.v1.json` (registered in `tests/schema/test_schemas.py`).
   - Added `schemas/evaluation-trial-result.v1.json`.

3. **Shared Evaluation Library (`libs/antex_core`):**
   - Added `libs/antex_core/eval_manifest.py` (`sha256_prompt`, `redact_trial_artifacts`, `assert_no_secrets_in_manifest`, `build_manifest`).
   - Added `libs/antex_core/eval_classification.py` (`classify_explicit_output` — explicit final text only, never hidden chain-of-thought).

4. **Refactored `services/eval-runner/`:**
   - Split into `adapters/` (`base.py`, `scripted_http.py`, `openai_compat.py`, `registry.py`), `corpus/tasks.v1.json`, `harness.py`, and thin `main.py`.
   - Enforces `ANTEX_EVAL_BUDGET_REQUESTS`, `ANTEX_EVAL_WALL_SECONDS`, and `ANTEX_EVAL_MAX_TRIALS` with cooperative cancellation.
   - Defaults `ANTEX_EVAL_AGENT_PROVIDER=none` so autonomous evaluation is honestly reported as `NOT_RUN` unless an operator explicitly configures an authorized provider and API key.
   - Added optional `GET /v1/integrity/verify` probe against `event-pipeline` and updated `services/eval-runner/Dockerfile` and `deploy/compose/docker-compose.yml`.

---

## 2. Files Added / Modified

- **Added:**
  - `docs/v0.4/EVALUATION_PROTOCOL.md`
  - `docs/v0.4/AGENT_ADAPTER_INTERFACE.md`
  - `schemas/evaluation-manifest.v1.json`
  - `schemas/evaluation-trial-result.v1.json`
  - `libs/antex_core/eval_manifest.py`
  - `libs/antex_core/eval_classification.py`
  - `services/eval-runner/adapters/__init__.py`
  - `services/eval-runner/adapters/base.py`
  - `services/eval-runner/adapters/scripted_http.py`
  - `services/eval-runner/adapters/openai_compat.py`
  - `services/eval-runner/adapters/registry.py`
  - `services/eval-runner/corpus/tasks.v1.json`
  - `services/eval-runner/harness.py`
  - `tests/unit/test_eval_manifest.py`
  - `tests/unit/test_eval_classification.py`
  - `tests/unit/test_eval_adapters.py`
  - `tests/unit/test_eval_harness.py`
  - `docs/phase-reports/PHASE_5_V04_REPORT.md`
- **Modified:**
  - `services/eval-runner/main.py`
  - `services/eval-runner/Dockerfile`
  - `deploy/compose/docker-compose.yml`
  - `tests/schema/test_schemas.py`

---

## 3. Verification (`bash scripts/ci.sh`)

- **Schema tests:** 5/5 PASS
- **Unit tests:** 46/46 PASS (0 skipped)
- **Security/hardening tests:** 12/12 PASS
- **Secret pattern scan:** Clean
- **Docker compose config:** OK

---

## 4. Residual Risks / Deferred

- **Autonomous agent pilot:** **NOT RUN** in CI (`sample_size: 0`); requires operator-supplied authorized provider credentials against an isolated local lab.
- **Operator-grade benign FP metric:** Uses client-observed 429/503 proxy until an internal event-query API is added.
- **Management bind addresses (`0.0.0.0`) and `localStorage` admin token:** Scheduled for Phase 6.
