# Antex v0.4 — Baseline Audit

**Audit Date:** 2026-12-10  
**Branch:** `main`  
**Commit:** `2efb8d6c42a1fd6c759caa6b2c5aa5897130c9f6`  
**Scope:** Local revalidation of v0.3.0 baseline findings from `antex_v04_cursor_package/reference/KNOWN_BASELINE_FINDINGS.md` and architecture review prior to v0.4 remediation. No application code was modified.

---

## 1. Revalidation of Known Baseline Findings

| Priority | Area | Finding | File / Function / Lines | Status |
|---|---|---|---|---|
| Critical | Agent fingerprint | Response body wraps environment data with `synthetic: True`, `session_id`, `correlation_id`, `risk_score`, `policy`; response headers expose `X-Antex-Session-Id`, `X-Antex-Correlation-Id`, `X-Antex-Risk-Score`. | `apps/gateway/main.py` (`agent_ingress`, lines 264–301) | **Confirmed** |
| Critical | Environment fingerprint | All `resolve_route()` responses include `"synthetic": True`; fallback returns `scenario_id`, `version`, `route`, `method`, and `"message": "graph_backed_stub"`. | `libs/antex_core/scenario_catalog.py` (`ScenarioCatalog.resolve_route`, lines 55–82) | **Confirmed** |
| High | Session ownership | Caller-supplied `X-Antex-Session-Id` header directly selects an existing entry in `_sessions` or creates a session with an attacker-chosen ID. | `apps/gateway/main.py` (`_session_for`, lines 83–102; `agent_ingress`, lines 151–152) | **Confirmed** |
| High | Ingress buffering | Full request body is buffered via `await request.body()` before comparing `len(body_bytes) > MAX_BODY_BYTES`. | `apps/gateway/main.py` (`agent_ingress`, lines 172–175) | **Confirmed** |
| High | Production test hooks | `X-Antex-Simulate-Auth-Fail: 1` header and `probe_schema` JSON body key directly increment production behavioral features (`auth_failure_burst`, `schema_probing`). | `apps/gateway/main.py` (`agent_ingress`, lines 183–188; `_update_features`, lines 118–128) | **Confirmed** |
| High | State bounds | `_sessions` and `_rate` are unbounded process-local dicts with no eviction, max-entry cap, or monotonic clock; `routes` set per session is unbounded. | `apps/gateway/main.py` (lines 33–34, 53–61, 89–101, 120) | **Confirmed** (runtime pressure verification required in Phase 2) |
| High | Evaluation | `eval-runner` uses static `urllib` mock clients; adversarial track sends `X-Antex-Simulate-Auth-Fail: 1` and checks `body["data"]["synthetic"]` and `risk_score >= 35`. | `services/eval-runner/main.py` (`run_mock_benign`, `run_mock_adversarial`, lines 21–57) | **Confirmed** |
| High | Environment coverage | Only three `GET` routes (`/v1/users`, `/v1/services`, `/v1/docs/handbook`) are graph-backed; all other routes/methods fall back to `graph_backed_stub`. | `libs/antex_core/scenario_catalog.py` (`ScenarioCatalog.resolve_route`, lines 59–82) | **Confirmed** |
| Medium/High | Bind defaults | Published management (`9443`) and deception (`9080`) host bindings default to `0.0.0.0`. | `deploy/compose/docker-compose.yml` (lines 48, 154) | **Confirmed** |
| Medium/High | Browser token | Admin UI reads long-lived admin token from `localStorage.getItem('antexAdminToken')`. | `apps/admin-ui/static/index.html` (lines 14, 24, 33) | **Confirmed** |
| Process | Phase gates | `PHASE_0_REPORT.md` marks Phase 0 human gate **PENDING**, while `PHASES_3_8_SUMMARY.md` marks Phases 3–8 **PASS** ("Autonomous build completion summary"). Additionally, `PHASE_0_REPORT.md` line 72 cites `PHASE_0_SCOPE_AND_DESIGN.md` which does not exist in the repository. | `docs/phase-reports/PHASE_0_REPORT.md` (lines 5, 72, 81), `docs/phase-reports/PHASES_3_8_SUMMARY.md` (lines 1–42) | **Confirmed** |

---

## 2. Additional Baseline Observations

- **Gateway FastAPI metadata & diagnostic routes:** `apps/gateway/main.py` initializes `FastAPI(title="Antex Gateway", version="0.3.0", description=...)` with default OpenAPI/docs enabled (`/openapi.json`, `/docs`, `/redoc`) and exposes `/healthz` and `/readyz` on the same listener as `/v1/{path:path}` (lines 36–40, 130–140).
- **Truncated JSON corruption:** When `len(encoded) > cap`, `apps/gateway/main.py` line 275 slices raw UTF-8 bytes (`[:cap]`), which can produce malformed JSON and still injects `"synthetic": True`.
- **Internal service auth & timeouts:** `_internal_json` uses a flat 10s timeout with no circuit breaker or fail-closed policy fallback; `_emit_event` silently swallows `httpx.HTTPError` (lines 64–81).
- **CI coverage gap:** `scripts/ci.sh` passes (17/17 tests across schema, unit, and compose hardening) and secret scan + `docker compose config -q` pass, but there are no integration or contract tests asserting absence of Antex metadata in agent-facing responses.

---

## 3. Current Data Flow and Trust Boundaries

```mermaid
flowchart LR
  subgraph untrusted [Untrusted Deception Plane]
    Agent[External Client or AI Agent]
  end

  subgraph deception [Gateway Listener :9080]
    GW[apps/gateway/main.py]
    Sess[_sessions / _rate in-memory]
  end

  subgraph internal [Internal Bus]
    BE[behavior-engine :9800]
    PE[policy-engine :9900]
    EE[environment-engine :9700]
    EP[event-pipeline :9600]
  end

  subgraph mgmt [Management Plane :9443]
    CA[control-api]
    UI[admin-ui localStorage]
  end

  Agent -->|"HTTP /v1/* + X-Antex-*"| GW
  GW --- Sess
  GW -->|"POST /v1/score"| BE
  GW -->|"POST /v1/decide"| PE
  GW -->|"POST /v1/handle"| EE
  GW -->|"POST /v1/events"| EP
  GW -->|"Leaks synthetic, risk_score, policy, X-Antex-*"| Agent
  UI -->|"X-Antex-Admin-Token"| CA
```

---

## 4. Foundations to Preserve

- Separate logical planes (`mgmt`, `deception`, `internal-bus`) and hardened Docker Compose defaults (non-root, read-only rootfs, `cap_drop: ALL`, `no-new-privileges`, resource limits).
- Deterministic synthetic graph generator (`libs/antex_core/generate_enterprise_it.py`) using `.invalid` domains and `antex_syn_*` synthetic tokens.
- Explainable rule-based scoring (`libs/antex_core/behavior_engine.py`) and deterministic policy engine (`libs/antex_core/policy_engine.py`) with zero external LLM calls in the enforcement path.
- Redaction utility (`libs/antex_core/redaction.py`) and hash-chained append-only event store (`services/event-pipeline/store.py`).
- Versioned JSON schemas (`schemas/*.v1.json`) and local CI script (`scripts/ci.sh`).

---

## 5. v0.3 to v0.4 Phase Mapping

| v0.3 Phase | v0.4 Remediation Phase |
|---|---|
| Phase 0 (Scope & Design) | Phase 0 — Baseline Audit & v0.4 Design |
| Phase 1–2 (Hardening & Gateway) | Phase 1 — Agent Boundary & Fingerprints; Phase 2 — Gateway, Session & Resource Safety |
| Phase 3 (Synthetic Environment) | Phase 3 — Coherent Synthetic Enterprise Environment |
| Phase 4–5 (Behavior & Adaptive Policy) | Phase 4 — Observable Behavior & Bounded Adaptation |
| Phase 6 (Evaluation Lab) | Phase 5 — Blind AI-Agent Evaluation |
| Phase 7–8 (Admin UI, Ops & Packaging) | Phase 6 — Management, Deployment & Release Hardening |
