# Antex v0.4 — Prioritized Implementation Backlog

Each phase requires explicit human approval before starting the next phase.

---

## Phase 1 — Agent Boundary and Fingerprint Remediation
- **Primary files:** `apps/gateway/main.py`, `services/environment-engine/main.py`, `libs/antex_core/scenario_catalog.py`, new DTO adapter module under `libs/antex_core/`, `tests/unit/` and `tests/integration/`.
- **Tasks:**
  1. Split `InternalEnvResult` from agent-facing response DTOs; strip `synthetic`, `risk_score`, `policy`, `session_id`, `correlation_id`, `scenario_id`, `version`, `provenance`.
  2. Remove `X-Antex-*` response headers; stop reflecting arbitrary `X-Antex-Correlation-Id`.
  3. Disable FastAPI `/openapi.json`, `/docs`, `/redoc` on deception listener; move `/healthz` and `/readyz` off the agent namespace.
  4. Replace `graph_backed_stub` with standard `404`/`405` error DTOs; normalize all `4xx`/`5xx` errors (no `kill_switch_active`, `session_terminated_by_policy`, or raw tracebacks).
- **Tests:** Forbidden-field/header contract tests across all routes and error paths; internal event-store assertions verifying operator telemetry is preserved.
- **Dependencies:** Phase 0 approval.
- **Migration note:** Existing `services/eval-runner/main.py` mock assertions will break when `synthetic` and `X-Antex-*` are removed; update scripted regression client accordingly.

## Phase 2 — Gateway, Session, and Resource Safety
- **Primary files:** `apps/gateway/main.py`, new `apps/gateway/session_store.py` (or `libs/antex_core/`), `schemas/session-lifecycle.v1.json`, `tests/security/`.
- **Tasks:**
  1. Replace `await request.body()` with streaming byte-counted reader returning `413` before buffering.
  2. Generate CSPRNG opaque session handles server-side; ignore client-supplied `X-Antex-Session-Id`.
  3. Add trusted-proxy CIDR configuration (`ANTEX_TRUSTED_PROXIES`, default empty).
  4. Bound `_sessions`, `_rate`, tracked routes, concurrency (`asyncio.Semaphore`), and upstream response reads (no mid-byte JSON slicing); switch to `time.monotonic()`.
  5. Add startup config validation, bounded upstream timeouts/circuit breaker, fail-closed policy/kill-switch handling, and single-worker guard.
- **Tests:** AC-01 (oversized chunked body), AC-02 (deep JSON), AC-03 (malformed JSON), AC-05 (delay cap), AC-06 (concurrency flood), AC-07 (stalled body), AC-10 (session hijack), kill-switch in-flight test.
- **Dependencies:** Phase 1.

## Phase 3 — Coherent Synthetic Enterprise Environment
- **Primary files:** `libs/antex_core/generate_enterprise_it.py`, `libs/antex_core/scenario_catalog.py`, `services/environment-engine/main.py`, `schemas/scenario-graph.v1.json`.
- **Tasks:**
  1. Expand `enterprise-it` graph with realistic fictional naming (retaining `.invalid` domains), coherent timelines, and entity families (users, departments, hosts, services, docs, tickets).
  2. Implement full route catalog from `INTERNAL_AND_EXTERNAL_CONTRACTS.md` with deterministic pagination/filtering/sorting and bounded transactional `POST`/`PATCH` for tickets.
  3. Validate referential integrity before scenario activation; strip internal provenance from external DTOs.
- **Tests:** Graph integrity, cross-service relationship tests, seed determinism, pagination/filter bounds, transactional rollback, zero provenance leakage.
- **Dependencies:** Phase 1 & 2.

## Phase 4 — Observable Behavior and Bounded Adaptation
- **Primary files:** `apps/gateway/main.py`, `libs/antex_core/behavior_engine.py`, `libs/antex_core/policy_engine.py`, `config/threat-scoring-rules.v1.json`, `config/engagement-policies.v1.json`.
- **Tasks:**
  1. Remove `X-Antex-Simulate-Auth-Fail` and `probe_schema` from production gateway.
  2. Derive features solely from observed events (route diversity/rate, method anomalies, synthetic auth denials, invalid IDs, malformed requests, cadence).
  3. Add bounded decay/windows, fail-closed unknown policy handling, and jittered/bounded adaptation that never contradicts prior disclosed state.
- **Tests:** Benign false-positive corpus, deterministic adversarial replay, no production test hooks, fail-closed policy tests.
- **Dependencies:** Phase 2 & 3.

## Phase 5 — Blind AI-Agent Evaluation
- **Primary files:** `services/eval-runner/`, `docs/v0.4/EVALUATION_PROTOCOL.md`, `docs/v0.4/AGENT_ADAPTER_INTERFACE.md`, result schemas.
- **Tasks:**
  1. Define provider-neutral `AgentAdapter` interface; separate scripted regression from autonomous agent trials.
  2. Enforce hard budgets, redaction, and `NOT RUN` reporting when no authorized provider is configured.
  3. Produce reproducible manifests and metric reports.
- **Dependencies:** Phase 1–4.

## Phase 6 — Management, Deployment, and Release Hardening
- **Primary files:** `deploy/compose/docker-compose.yml`, `apps/control-api/main.py`, `apps/admin-ui/static/index.html`, `deploy/hardening/`, `docs/`.
- **Tasks:**
  1. Change default `ANTEX_MGMT_BIND_IP` and `ANTEX_DECEPTION_BIND_IP` from `0.0.0.0` to `127.0.0.1` (explicit opt-in for external exposure).
  2. Replace `localStorage` admin token with short-lived server-side session (`Secure`, `HttpOnly`, `SameSite=Strict` cookie + CSRF protection + logout); keep header-token flow for API automation.
  3. Verify egress-deny (including DNS), backup/restore, upgrade/rollback, pinned base images/deps, and signed release checksums.
- **Dependencies:** Phase 1–5.
