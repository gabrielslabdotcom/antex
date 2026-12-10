# Antex v0.4 — Phase 1 Report (Agent-Facing Contract and Fingerprint Remediation)

- **Phase / Title:** Phase 1 — Agent-Facing Contract and Fingerprint Remediation
- **Date / Time / Timezone:** 2026-12-10 14:05 EST (UTC-5)
- **Branch:** `main`
- **Base Commit:** `2efb8d6c42a1fd6c759caa6b2c5aa5897130c9f6`
- **Human Approval State:** **PENDING** — Stopped at Phase 1 gate. Awaiting explicit operator approval before starting Phase 2.

---

## 1. Changed / Created Files

- `libs/antex_core/enterprise_contract.py` (created) — `InternalEnvResult`, `make_error`, `ENTERPRISE_IT_ROUTES`, forbidden key/header scanners
- `schemas/enterprise-error.v1.json` (created) — JSON Schema for standard enterprise error DTO
- `libs/antex_core/scenario_catalog.py` (modified) — `resolve_route()` returns `InternalEnvResult` with clean DTOs, explicit route catalog, `404`/`405` + `Allow` header, no `synthetic` or `graph_backed_stub`
- `services/environment-engine/main.py` (modified) — `/v1/handle` serializes `InternalEnvResult` via `dataclasses.asdict`
- `apps/gateway/main.py` (modified) — disabled `/openapi.json`, `/docs`, `/redoc`; removed `/healthz` and `/readyz` from deception listener; normalized HTTP/unhandled exceptions to standard error DTOs; mapped `InternalEnvResult` directly to response body/status/headers; stripped `X-Antex-*` response headers; fixed JSON truncation to return valid JSON error DTO; enriched `response.sent` internal events
- `services/eval-runner/main.py` (modified) — updated scripted protocol regression assertions for clean external contract; explicitly labeled `non_agent_regression: True` and `autonomous_agent_evaluation: "NOT_RUN"`
- `tests/unit/test_enterprise_contract.py` (created)
- `tests/unit/test_scenario_catalog_agent_contract.py` (created)
- `tests/unit/test_gateway_agent_contract.py` (created)
- `docs/v0.4/INTERNAL_AND_EXTERNAL_CONTRACTS.md` (modified) — added Phase 1 implemented examples
- `docs/phase-reports/PHASE_1_V04_REPORT.md` (created)

---

## 2. Commands Executed and Actual Outputs

### Pre-Change Baseline CI
```bash
bash scripts/ci.sh
```
- **Exit Code:** `0` — **PASS** (5 schema, 6 unit, 6 security static, secret scan clean, compose config OK).

### Post-Change Full CI
```bash
bash scripts/ci.sh
```
- **Exit Code:** `0` — **PASS**
- **Actual Output (summary):**
  - `tests/schema`: Ran 5 tests in 0.003s — `OK`
  - `tests/unit`: Ran 18 tests in 0.022s — `OK (skipped=2)`
    - 16 unit/contract tests **PASS** (`test_enterprise_contract`, `test_scenario_catalog_agent_contract`, `TestGatewayStaticContract`, `test_integrity_and_redaction`, `test_scenario_behavior_policy`)
    - 2 `TestClient` runtime tests in `TestGatewayAgentContractRuntime` **SKIPPED** (`fastapi/httpx not installed in local python3`)
  - `tests/security`: Ran 6 tests in 0.002s — `OK`
  - Secret pattern scan: `Secret pattern scan clean.`
  - `docker compose -f deploy/compose/docker-compose.yml config -q`: `docker compose config OK.`

---

## 3. Tests Not Run and Reasons

| Test Category | Status | Reason |
|---|---|---|
| `TestGatewayAgentContractRuntime` (`TestClient`) | **NOT RUN (skipped)** | `fastapi` and `httpx` are not installed in the host `python3` environment; run inside the gateway container or a virtualenv with `apps/gateway/requirements.txt` installed. |
| Full Docker Compose live stack smoke | **NOT RUN** | Deferred to isolated appliance runtime verification. |
| Autonomous AI-agent evaluation | **NOT RUN** | Deferred to Phase 5; no autonomous provider configured. |

---

## 4. Security Implications and Remaining Risks

- **Remediated in Phase 1:** Agent-facing `synthetic`, `risk_score`, `policy`, `graph_backed_stub`, `X-Antex-*` response headers, FastAPI OpenAPI/docs exposure, `/healthz`/`/readyz` on deception listener, internal error reason leakage (`kill_switch_active`, `session_terminated_by_policy`), and mid-byte JSON truncation.
- **Remaining Risks (scheduled for Phases 2–6):**
  - Caller-supplied `X-Antex-Session-Id` can still select an existing session in `_sessions` (Phase 2).
  - Full request body is still buffered via `await request.body()` before size check; `_sessions`/`_rate` maps are unbounded (Phase 2).
  - Overtly synthetic names (`SynthCorp`, `Alice Synth`) remain in `generate_enterprise_it.py` (Phase 3).
  - Production test hooks (`X-Antex-Simulate-Auth-Fail`, `probe_schema`) remain in `apps/gateway/main.py` (Phase 4).
  - `0.0.0.0` bind defaults and `localStorage` admin token remain (Phase 6).

---

**GATE:** Phase 1 is complete. Do not start Phase 2 (`Gateway, Session and Resource Safety`) until the human operator explicitly approves.
