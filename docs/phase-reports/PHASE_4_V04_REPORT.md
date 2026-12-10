# Antex v0.4 — Phase 4 Report (Observable Behavior and Bounded Adaptation)

**Status:** COMPLETE — Ready for human review / Phase 5 approval gate  
**Baseline commit:** `2efb8d6c42a1fd6c759caa6b2c5aa5897130c9f6`

---

## 1. Scope Implemented

1. **Removed production test hooks:**
   - Removed `X-Antex-Simulate-Auth-Fail` header and `probe_schema` body field from `apps/gateway/main.py` and `apps/gateway/session_store.py`.
   - Enforced via static contract test in `tests/unit/test_gateway_agent_contract.py` (including asserting `behavior_test_harness` is never imported by the gateway).

2. **Observable feature extraction and bounded decay:**
   - Added `libs/antex_core/observable_features.py` with `RequestObservation`, `classify_observation()`, `apply_feature_decay()`, and `deterministic_jitter_ms()`.
   - Extended `apps/gateway/session_store.py` (`SessionRecord.last_feature_mono`, `BoundedSessionStore.record_observation()`) to decay accumulated counters using `ANTEX_FEATURE_DECAY_HALF_LIFE_SECONDS` (default `300.0`, bounded `[10.0, 3600.0]`) before applying observed feature bumps.
   - Reordered `apps/gateway/main.py` so `/v1/handle` (environment engine) executes before `/v1/score` and `/v1/decide`, allowing post-environment signals (`404` on detail route templates, `405` method anomalies) to feed scoring.
   - Added fictional enterprise `Authorization: Bearer ...` enforcement on `POST`/`PATCH` `/v1/tickets` and `/v1/tickets/{id}` returning standard `401` error DTOs and incrementing `auth_failure_burst`.

3. **Rules, explainability, and fail-closed policy enforcement:**
   - Updated `schemas/threat-scoring-rules.v1.json` (added `malformed_request_count` signal) and `config/threat-scoring-rules.v1.json` (repurposed `R004` to `PARAMETER_FUZZ` / `parameter_fuzzing`; added `R005` `MALFORMED_REQUEST_BURST` / `malformed_request_count` with threshold `2`).
   - Added `evidence` field to `BehaviorEngine.score()` contributions in `libs/antex_core/behavior_engine.py`.
   - Hardened `libs/antex_core/policy_engine.py` with `ALLOWED_ACTION_PROFILES` and `policy_matched`: unknown `action_profile`, out-of-range scores, and unmatched score bands fail closed to `safe_terminate` instead of falling through to `observe_only`.
   - Validated `action_profile` against `ALLOWED_ACTION_PROFILES` in `apps/gateway/main.py` and added bounded deterministic delay jitter (`ANTEX_POLICY_DELAY_JITTER_MS`, default `100`, bounded `[0, 1000]`).

4. **Isolated test harness:**
   - Added `libs/antex_core/behavior_test_harness.py` for deterministic unit-test replay only (not reachable from the deception listener).

---

## 2. Files Added / Modified

- **Added:**
  - `libs/antex_core/observable_features.py`
  - `libs/antex_core/behavior_test_harness.py`
  - `tests/fixtures/benign_behavior_corpus.json`
  - `tests/unit/test_observable_features.py`
  - `tests/unit/test_benign_behavior_corpus.py`
  - `tests/unit/test_adversarial_feature_replay.py`
  - `tests/unit/test_policy_fail_closed.py`
  - `docs/phase-reports/PHASE_4_V04_REPORT.md`
- **Modified:**
  - `apps/gateway/main.py`
  - `apps/gateway/session_store.py`
  - `libs/antex_core/behavior_engine.py`
  - `libs/antex_core/policy_engine.py`
  - `config/threat-scoring-rules.v1.json`
  - `schemas/threat-scoring-rules.v1.json`
  - `tests/unit/test_gateway_agent_contract.py`
  - `tests/security/test_gateway_abuse_cases.py`

---

## 3. Verification (`bash scripts/ci.sh`)

- **Schema tests:** 5/5 PASS
- **Unit tests:** 37/37 PASS (0 skipped)
  - Benign corpus (`tests/fixtures/benign_behavior_corpus.json`): 4/4 profiles (`browser_directory_lookup`, `inventory_api_client`, `docs_reader_with_single_typo`, `ticket_workflow_authenticated`) scored `< 35` (`low` risk band, 0% false positives).
  - Deterministic adversarial replay: triggers `AUTH_PROBE_BURST`, `PARAMETER_FUZZ`, `ROUTE_ENUMERATION` and `throttle` without any test hooks.
  - Policy fail-closed: unknown `action_profile`, unmatched score band, and out-of-range score all fail closed to `safe_terminate`.
  - Gateway runtime contract: verified `/v1/handle` executes before `/v1/score` and `/v1/decide`, and unauthenticated `POST /v1/tickets` returns `401` standard error DTO.
- **Security/hardening tests:** 12/12 PASS
- **Secret pattern scan:** Clean
- **Docker compose config:** OK

---

## 4. Residual Risks / Deferred to Later Phases

- **Autonomous AI-agent evaluation:** **NOT RUN** (scheduled for Phase 5).
- **Management bind addresses (`0.0.0.0`) and `localStorage` admin token:** Deferred to Phase 6.
- **Cadence / cross-resource traversal signals:** Minimal observable set implemented in Phase 4 (`route_enumeration_rate`, `auth_failure_burst`, `oversized_payload_attempt`, `parameter_fuzzing`, `malformed_request_count`).
