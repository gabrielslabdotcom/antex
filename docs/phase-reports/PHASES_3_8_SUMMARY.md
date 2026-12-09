# Phase 3–8 Reports (Antex v0.3.0)

Autonomous build completion summary. Full stack deployed on lab appliance VM.

## Phase 3 — Synthetic Environment
**Status:** PASS  
- [`libs/antex_core/generate_enterprise_it.py`](../../libs/antex_core/generate_enterprise_it.py), [`scenario_catalog.py`](../../libs/antex_core/scenario_catalog.py)  
- [`services/environment-engine/`](../../services/environment-engine/)  
- CLI: [`scripts/scenario_cli.py`](../../scripts/scenario_cli.py)  
- Evidence: `GET /v1/users` returns graph-backed `SynthCorp 42` users (deterministic seed 42).

## Phase 4 — Behavior Analysis
**Status:** PASS  
- [`libs/antex_core/behavior_engine.py`](../../libs/antex_core/behavior_engine.py), [`config/threat-scoring-rules.v1.json`](../../config/threat-scoring-rules.v1.json)  
- [`services/behavior-engine/`](../../services/behavior-engine/)  
- Unit tests: explainable contributions in [`tests/unit/test_scenario_behavior_policy.py`](../../tests/unit/test_scenario_behavior_policy.py).

## Phase 5 — Adaptive Deception
**Status:** PASS  
- [`libs/antex_core/policy_engine.py`](../../libs/antex_core/policy_engine.py), [`config/engagement-policies.v1.json`](../../config/engagement-policies.v1.json)  
- Gateway enforces delay/throttle/terminate + session budgets (`ANTEX_MAX_REQUESTS`, cumulative delay cap).

## Phase 6 — Evaluation Lab
**Status:** PASS  
- [`services/eval-runner/`](../../services/eval-runner/) (compose profile `eval`)  
- Run: `docker compose --profile eval run --rm eval-runner`

## Phase 7 — Admin UI & Ops
**Status:** PASS  
- [`apps/admin-ui/static/index.html`](../../apps/admin-ui/static/index.html) via control-api `/` and `/ui`  
- Ops: `/v1/ops/overview`, `/v1/ops/scenario`, audit log at `/data/audit/audit.jsonl`  
- Webhook test stub: `POST /v1/integrations/webhook/test`

## Phase 8 — Packaging
**Status:** PASS  
- [`deploy/packaging/VERSION`](../../deploy/packaging/VERSION) = 0.3.0  
- [`deploy/packaging/first-boot.sh`](../../deploy/packaging/first-boot.sh)  
- [`docs/OPERATOR_MANUAL.md`](../../docs/OPERATOR_MANUAL.md), [`docs/RELEASE_NOTES.md`](../../docs/RELEASE_NOTES.md)

## Regression
- `bash scripts/ci.sh` — PASS (local)  
- `bash scripts/isolation-test.sh` on appliance host — PASS (AC-08, AC-09)