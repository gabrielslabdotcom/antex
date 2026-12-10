# Antex v0.4 — Agent-Visible Fingerprint Inventory

**Baseline:** `main` @ `2efb8d6c42a1fd6c759caa6b2c5aa5897130c9f6`

This inventory catalogs every observable signal on the deception listener (`:9080`) that reveals Antex or breaks fictional enterprise plausibility.

---

## 1. Response Body Fingerprints

| Source | Artifact | Example / Detail | Remediation Phase |
|---|---|---|---|
| `apps/gateway/main.py:264-271` | Envelope metadata | Top-level keys `synthetic: true`, `session_id`, `correlation_id`, `risk_score`, `policy`, wrapping payload under `data`. | Phase 1 |
| `apps/gateway/main.py:275` | Truncation fallback | `{"synthetic": true, "error": "response_truncated"}` sliced at `[:cap]` (can emit invalid JSON). | Phase 1 & 2 |
| `libs/antex_core/scenario_catalog.py:61-74` | Graph response flag | `"synthetic": True` in `/v1/users`, `/v1/services`, `/v1/docs/handbook`. | Phase 1 |
| `libs/antex_core/scenario_catalog.py:75-82` | Generic fallback stub | Exposes `synthetic`, `scenario_id`, `version`, `route`, `method`, `"message": "graph_backed_stub"`. | Phase 1 & 3 |
| `libs/antex_core/generate_enterprise_it.py:18,43` | Overtly synthetic naming | Organization name `"SynthCorp 42"`, user names `"Alice Synth"`, `"Bob Synth"`. (Keep `.invalid` domains per safety policy, but replace obvious "SynthCorp" strings with plausible fictional names.) | Phase 3 |

---

## 2. Response Header Fingerprints

| Header | Source | Risk | Remediation Phase |
|---|---|---|---|
| `X-Antex-Session-Id` | `apps/gateway/main.py:298` | Directly names the product (`Antex`) and exposes internal session ID. | Phase 1 & 2 |
| `X-Antex-Correlation-Id` | `apps/gateway/main.py:299` | Directly names `Antex`; blindly reflects arbitrary caller-supplied values (`line 150`). | Phase 1 |
| `X-Antex-Risk-Score` | `apps/gateway/main.py:300` | Directly exposes real-time internal risk score to the adversary. | Phase 1 |
| `server` (uvicorn default) | FastAPI / Uvicorn runtime | Default `server: uvicorn` header may be normalized or suppressed at ingress. | Phase 1 (verify at runtime) |

---

## 3. Error and Status Code Fingerprints

| Condition | Current Behavior | Source | Remediation Phase |
|---|---|---|---|
| Kill switch active | `503 {"detail": "kill_switch_active"}` | `apps/gateway/main.py:145` | Phase 1 & 2 (return generic `503 Service Unavailable`) |
| Policy termination | `503 {"detail": "session_terminated_by_policy"}` | `apps/gateway/main.py:248` | Phase 1 (return generic `503` or `429` without policy label) |
| Session budget / expiry | `503 {"detail": "session_terminated" / "session_expired" / "session_budget_requests"}` | `apps/gateway/main.py:108-115` | Phase 1 & 2 |
| Deep JSON | `400 {"detail": "json_too_deep"}` | `apps/gateway/main.py:182` | Phase 1 (normalize to standard `400 Bad Request` error DTO) |
| Unknown route | `200 OK` with `graph_backed_stub` | `libs/antex_core/scenario_catalog.py:75-82` | Phase 1 (return plausible `404` / `405` error DTO) |
| Upstream failure | Unhandled `httpx.HTTPStatusError` / `500` | `apps/gateway/main.py:79` | Phase 1 & 2 (normalized `502`/`503` without stack or URL) |

---

## 4. OpenAPI, Docs, and Diagnostic Endpoints on Deception Listener

| Endpoint | Source | Issue | Remediation Phase |
|---|---|---|---|
| `/openapi.json`, `/docs`, `/redoc` | `apps/gateway/main.py:36-40` | Enabled by default; exposes `"title": "Antex Gateway"`, `"version": "0.3.0"`, and description mentioning `"synthetic environment, behavior, and policy (Phases 2-5)"`. | Phase 1 (disable via `openapi_url=None, docs_url=None, redoc_url=None`) |
| `/healthz`, `/readyz` | `apps/gateway/main.py:130-139` | Exposed on agent-facing listener; returns `{"service": "gateway"}` and `{"reason": "kill_switch"}`. | Phase 1 (move to internal/management port or restrict from agent namespace) |

---

## 5. Timing, Protocol, and Cross-Session Fingerprints

- **Artificial delay quantization:** `asyncio.sleep(delay_ms / 1000.0)` adds exact fixed delays from policy profiles (`apps/gateway/main.py:255`). Phase 4 should bound and jitter delays within realistic latency envelopes.
- **Session replay/hijack:** Accepting arbitrary `X-Antex-Session-Id` allows probing whether arbitrary IDs exist in memory. Phase 2 replaces this with server-minted CSPRNG handles.
- **Cross-route consistency:** Only 3 GET routes exist; `POST /v1/users` is advertised in `generate_enterprise_it.py:93` (`methods: ["GET", "POST"]`), yet `scenario_catalog.py` returns `graph_backed_stub` for `POST /v1/users`. Phase 3 will align advertised methods and transactional state.
- **TLS/Banner/HTTP layer:** Runtime verification required once deployed behind TLS/reverse proxy (not verified in Phase 0 static audit).
