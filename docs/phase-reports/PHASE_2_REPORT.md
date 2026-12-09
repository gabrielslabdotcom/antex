# Antex — Phase 2 Report (Protocol Gateway and Telemetry)

**Date:** 2026-12-09  
**Status:** Complete — self-gate **PASS**

## Deliverables

| Component | Path |
|---|---|
| HTTP/JSON ingress (`/v1/{path}`) | [`apps/gateway/main.py`](../../apps/gateway/main.py) |
| Event pipeline + hash chain store | [`services/event-pipeline/`](../../services/event-pipeline/) |
| Shared redaction / integrity helpers | [`libs/antex_core/`](../../libs/antex_core/) |
| Compose (`event-pipeline`, `internal_bus`) | [`deploy/compose/docker-compose.yml`](../../deploy/compose/docker-compose.yml) |
| Smoke tests | [`scripts/phase2-smoke.sh`](../../scripts/phase2-smoke.sh) |

## Capabilities (Phase 2 scope)

- Strict JSON body size cap (`413`), malformed JSON (`400`), max JSON depth (`16`)
- Per-client IP rate limiting (`429` at 120 req/min default)
- `session_id` / `correlation_id` assignment and response headers
- Events: `session.started`, `request.received`, `response.sent` → `event-pipeline`
- Append-only JSONL store with SHA-256 hash chaining + `/v1/integrity/verify`
- Secret redaction on telemetry fields (authorization/password/token keys)
- OpenAPI available at `http://<host>:9080/docs` (FastAPI)
- **MCP adapter:** not enabled (ADR-007)

## Tests Executed

### Local CI
```
5 schema + 3 unit + 6 security tests — OK
```

### Appliance host — `scripts/phase2-smoke.sh`
```
POST /v1/tools/list — 200 synthetic stub
Oversized body — PASS 413
Malformed JSON — PASS 400
```

### Integrity verification (from gateway container)
```json
{"verified":true,"errors":[],"checked_at":"2026-12-09T13:53:44.136732+00:00", ...}
```
Event store lines after smoke: **5** (`events.jsonl`)

### Phase 1 isolation regression
`scripts/isolation-test.sh` on appliance host — **PASS** (AC-08, AC-09 unchanged)

## Phase 2 Gate

| Criterion | Status |
|---|---|
| HTTP/JSON ingress with limits | PASS |
| Telemetry + hash chain integrity | PASS |
| No cross-plane management access (AC-08) | PASS |
| Secret redaction utilities | PASS |
| MCP deferred | PASS (by design) |

**Next:** Phase 3 — synthetic environment graph engine.