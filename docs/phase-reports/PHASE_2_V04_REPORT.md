# Antex v0.4 — Phase 2 Report (Gateway, Session and Resource Safety)

- **Phase / Title:** Phase 2 — Gateway, Session and Resource Safety
- **Date / Time / Timezone:** 2026-12-10 14:10 EST (UTC-5)
- **Branch:** `main`
- **Base Commit:** `2efb8d6c42a1fd6c759caa6b2c5aa5897130c9f6`
- **Human Approval State:** **PENDING** — Stopped at Phase 2 gate. Awaiting explicit operator approval before starting Phase 3.

---

## 1. Changed / Created Files

- `libs/antex_core/gateway_safety.py` (created) — `GatewayBudget`, `load_gateway_budget`, `assert_single_worker`, `parse_trusted_proxies`, `resolve_client_ip`, `client_binding_key`, `BoundedLRUMap`, `BoundedRateLimiter`
- `apps/gateway/budget.py` (created) — budget re-exports
- `apps/gateway/session_store.py` (created) — `BoundedSessionStore` with CSPRNG IDs, client binding, monotonic TTL/sweep, per-client & global LRU caps, bounded route tracking
- `apps/gateway/ingress.py` (created) — `read_stream_bounded` streaming body reader with byte ceiling and chunk/total timeouts
- `apps/gateway/internal_client.py` (created) — `SimpleCircuitBreaker` and `InternalClient` (`connect=1.0s`, `read=3.0s`, no POST retries)
- `apps/gateway/main.py` (modified) — lifespan startup validation + periodic sweep, `concurrency_sem`, `BoundedSessionStore` + `enterprise_sess` cookie (ignores `X-Antex-Session-Id`), `read_stream_bounded`, monotonic budgets, kill-switch re-checks before/after delay
- `apps/gateway/Dockerfile` (modified) — `COPY apps/gateway/*.py ./` and explicit `--workers 1`
- `deploy/compose/docker-compose.yml` (modified) — added Phase 2 gateway budget and `ANTEX_TRUSTED_PROXIES` env vars
- `tests/unit/test_gateway_safety.py` (created)
- `tests/security/test_gateway_abuse_cases.py` (created)
- `docs/v0.4/SESSION_AND_INGRESS_DESIGN.md` (modified) — added Phase 2 implementation notes
- `docs/phase-reports/PHASE_2_V04_REPORT.md` (created)

---

## 2. Commands Executed and Actual Outputs

### Post-Change Full CI
```bash
bash scripts/ci.sh
```
- **Exit Code:** `0` — **PASS**
- **Actual Output (summary):**
  - `tests/schema`: Ran 5 tests in 0.003s — `OK`
  - `tests/unit`: Ran 23 tests in 0.034s — `OK (skipped=2)` (`TestGatewayAgentContractRuntime` skipped: `fastapi/httpx` not installed in host `python3`)
  - `tests/security`: Ran 12 tests in 0.059s — `OK` (6 compose hardening + 6 gateway abuse-case tests)
  - Secret pattern scan: `Secret pattern scan clean.`
  - `docker compose -f deploy/compose/docker-compose.yml config -q`: `docker compose config OK.`

---

## 3. Abuse-Case Coverage Matrix

| Case | Description | Status | Evidence |
|---|---|---|---|
| AC-01 | Oversized chunked body rejected during streaming | **PASS** (unit/async) | `test_ac01_streaming_body_aborts_before_full_buffering` |
| AC-04 | Route cardinality & rate-limit map bounded | **PASS** (unit) | `test_ac04_route_cardinality_and_rate_map_bounded` |
| AC-07 | Stalled body read timeout | **PASS** (unit/async) | `test_ac07_stalled_body_times_out` |
| AC-10 | Session hijack blocked + expiry reclamation | **PASS** (unit) | `test_ac10_session_hijack_and_expiry_reclamation` |
| Circuit breaker | Opens on threshold, half-open recovery | **PASS** (unit) | `test_circuit_breaker_opens_and_recovers` |
| AC-02 / AC-03 / AC-05 / AC-06 / live kill-switch HTTP | Full FastAPI/Uvicorn HTTP runtime tests | **NOT RUN** | `fastapi`/`httpx` not installed in host `python3`; run inside gateway container or virtualenv |

---

## 4. Remaining Risks (Phases 3–6)

- Overtly synthetic names (`SynthCorp`, `Alice Synth`) and limited route breadth remain in `generate_enterprise_it.py` (Phase 3).
- Production test hooks (`X-Antex-Simulate-Auth-Fail`, `probe_schema`) remain in `apps/gateway/main.py` (Phase 4).
- Autonomous AI-agent evaluation is still **NOT RUN** (Phase 5).
- `0.0.0.0` compose bind defaults and `localStorage` admin token remain (Phase 6).

---

**GATE:** Phase 2 is complete. Do not start Phase 3 (`Coherent Synthetic Enterprise Environment`) until the human operator explicitly approves.
