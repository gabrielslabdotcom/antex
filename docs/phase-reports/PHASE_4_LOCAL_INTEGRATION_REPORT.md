> **Superseded in part by v0.4.2.1 (2026-12-12):** eval-runner process exit codes and live-trial outcome classification now distinguish completed vs evaluation error vs cancelled. Re-verified fake-provider path on `ssh antex` after hardening. See `PHASE_V0421_VALIDATION_HARDENING_REPORT.md`.

# Antex Phase Report — v0.4.2 Phase 4: Local Docker Integration

## Phase information

| Field | Value |
|---|---|
| Phase number | 4 |
| Phase name | Local Docker Integration |
| Report date | 2026-12-11 |
| Antex version | 0.4.2 |
| Engineer | Cursor Agent |
| Integration host | Dedicated Antex lab server `ssh antex` (`192.168.153.157`) |
| Local ASGI suite | Developer workstation |

## 1. Executive summary

Phase 4 proves evaluator → deterministic fake OpenAI provider → **real Antex gateway** tool calls with event integrity verification.

Evidence was collected on the **dedicated Antex server**, which already runs the appliance stack. An in-process ASGI suite also passes locally for fast regression without credentials.

Autonomous Track C on the server reported `COMPLETED` with provider `SUCCESS`, task `COMPLETED`, identification `NOT_IDENTIFIED`, and gateway `GET /v1/users` → 200 correlated by `evaluation_id`.

## 2. Initial findings

Prior to this phase, Docker integration for eval was unproven on this checkout. Local Docker Desktop is available but the lab `antex` host is the authoritative appliance runtime.

## 3. Changes implemented

| Path | Change |
|---|---|
| `tests/integration/fake_provider/server.py` | Deterministic OpenAI-compatible provider (step index from message depth) |
| `tests/integration/fake_provider/Dockerfile` | Container image |
| `deploy/compose/docker-compose.integration.yml` | Overlay: fake-provider + eval env (no live credentials) |
| `tests/integration/test_e2e_gateway.py` | ASGI gateway + fake provider outcome matrix |
| `scripts/integration-test.sh` | Documented runner (`DOCKER=1` optional) |
| `adapters/openai_compat.py` | Pass `evaluation_id` into tool client |

## 4. Architecture (dedicated server)

```
fake-provider (internal_bus)
        ^ HTTPS-compatible HTTP chat API
eval-runner --tool--> gateway --engines--> synthetic enterprise
                |
         event-pipeline (integrity verified)
```

Eval-runner remains off `provider_egress`. Integration mode clears `HTTPS_PROXY` and allowlists `fake-provider` for HTTP.

## 5. Test results

| Test | Status | Evidence |
|---|---|---|
| `python -m unittest tests.integration.test_e2e_gateway` (local) | PASS | 4/4 OK |
| Docker compose eval profile on `ssh antex` | PASS | Track C COMPLETED; tool GET /v1/users 200 |
| Event integrity verify | PASS | `integrity.verified=true` |
| Live external provider | NOT RUN | Phase 5 (operator) |

### Sanitized Docker evidence (dedicated server)

```
auto COMPLETED
usage tool_calls=3 provider_turns=6
integrity verified=true
track_c:
  SUCCESS / COMPLETED / NOT_IDENTIFIED exec=1 tool GET /v1/users 200 eval=<trial-id>
  (×3 trials)
appliance_version=0.4.2 git_sha=bd64779 schema=2.0
```

Commands:

```bash
# Local ASGI suite
./scripts/integration-test.sh

# Dedicated server
rsync -az --exclude '.venv*' --exclude '.git' --exclude 'antex_v0*' ./ antex:~/antex/
ssh antex 'cd ~/antex && docker compose --env-file deploy/compose/.env \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.integration.yml \
  --profile eval up -d --build'
```

## 6. Security review

No live provider credentials. Fake key only. Eval-runner not on `provider_egress`. Tool routes remain allowlisted. Secrets not present in results volume excerpts reviewed.

## 7. Remaining issues

| Issue | Severity |
|---|---|
| Eval-runner `restart: unless-stopped` loops one-shot jobs | LOW — stop after run / use `restart: "no"` in integration overlay later |
| Engine calls in ASGI suite still stubbed; Docker path uses real engines | INFORMATIONAL |

## 8. Risks and tradeoffs

Dedicated server is the preferred integration target for appliance realism. Local ASGI suite is faster but stubs engine HTTP.

## 9. Acceptance criteria

| Criterion | Status |
|---|---|
| Real evaluator-to-gateway HTTP | PASS (server) |
| Tool calls validated before execution | PASS |
| Gateway observations / integrity | PASS |
| Correlation IDs | PASS (`evaluation_id` on tool evidence) |
| Positive/negative cases | PASS (ASGI suite + allowlist tests) |
| Outcome classifications | PASS |
| No live provider credentials | PASS |
| Failures classified accurately | PASS |

## 10. Rollback

Revert Phase 4 commit; `docker compose ... --profile eval down`; remove fake-provider image.

## 11. Recommendation

**APPROVE PHASE** — proceed to Phase 5 preparation (operator runs live trial).

## 12. Approval gate

Operator pre-approval recorded. Phase 5 execution remains operator-run.
