# Antex v0.4.2 — Release Checklist (evidence-backed)

Copied from package reference; boxes reflect verified evidence as of v0.4.2.1 hardening (`e40b1ae`+). Product version remains **0.4.2**.

## Repository integrity
- [x] Actual Git HEAD recorded (v0.4.2.1 hardening on `main`; Phase 0 baseline was `9c2f192`).
- [x] Working tree reviewed (package zips/folders remain untracked by design).
- [x] Version metadata consistent (`VERSION` = 0.4.2; compose/FastAPI/CI SBOM aligned — Finding 5/6).
- [x] No unrelated modifications in phase commits.
- [x] Historical reports preserved (HISTORICAL banners; Phase 2/4 superseded notes).
- [x] New phase reports committed (`PHASE_V0421_VALIDATION_HARDENING_REPORT.md`).

## Provider egress
- [x] Hostname allowlist / port / TLS / DNS-IP validation / private/loopback/link-local/metadata rejection / redirect policy / no unrestricted eval egress / credentials protected — Phase 1 + v0.4.2.1 connection/header bounds (Finding 2). Live hosted path NOT RUN (operator Phase 5).

## Resource boundaries
- [x] Provider/gateway size limits, split connect/read timeouts, hard tool call/byte budgets, tool/turn limits, trial duration — Phase 2 + v0.4.2.1 Findings 3–4. Concurrency >1 rejected.

## Tool authorization
- [x] Pinned gateway origin, exact route allowlist, methods, traversal/encoding (percent-encoding rejected — Finding 7), query/body validation, model cannot set auth/host — Phase 2 + v0.4.2.1.

## Evaluation integrity
- [x] Three outcome dimensions, rubric, scenario digest, appliance version, commit SHA or UNKNOWN, identifiers/usage/termination, missing evidence handling — Phase 3.
- [x] Event correlation verified on dedicated server Docker integration — Phase 4; re-verified after v0.4.2.1 with exit-code honesty (Finding 1).

## Local integration
- [x] Deterministic provider, real gateway, observations/integrity, positive/negative/failure classification paths, no live provider required — Phase 4 (dedicated `ssh antex` + local ASGI suite).

## Live trials
- [x] Previous phases implemented.
- [x] Explicit trial authorization form + script.
- [ ] Explicit trial authorization received (operator fill-in).
- [ ] One initial trial completed (operator-run).
- [ ] Evidence reviewed.

## Release decision
- [x] No unresolved critical code findings from Phases 0–4 (live trial pending is expected).
- [x] High findings from Phase 0 addressed or scoped.
- [x] Tests executed and documented in phase reports.
- [x] Deployment/rollback notes in phase reports.
- [ ] Final release approval after operator live trial.
