> **HISTORICAL:** This report reflects the repository state at the time it was written. It is preserved unchanged for audit trail. See `docs/phase-reports/PHASE_0_V042_REVALIDATION_REPORT.md` and `docs/phase-reports/V041_FINDINGS_REMEDIATION_MAP.md` for current status.

# Antex Phase Report — v0.4.1 Phase 0 Baseline Audit

- **Phase/date:** Phase 0 — Baseline Audit / 2026-12-10
- **Repository/branch:** `gabrielslabdotcom/antex` / `main`
- **Baseline HEAD/final HEAD:** `a9b755324a800da05af4398b53d8fa055403d74a` / `a9b755324a800da05af4398b53d8fa055403d74a`
- **Working tree clean:** Untracked remediation package files only (`antex_v041_cursor_package/`, `antex_v041_cursor_remediation_package.zip`, `antex_v04_cursor_package/`, `antex_v04_cursor_package.zip`); no tracked modifications during Phase 0.

## Summary
Audited `main` at `a9b7553` against `antex_v041_cursor_package` and the operator review. All 9 baseline findings were confirmed (8 fully open, 1 partially open). Local CI tests pass (5 schema, 48 unit, 15 security), but GitHub Actions container build fails due to missing `ANTEX_INTERNAL_TOKEN`, `scripts/ci.sh` fails open when `rg` is absent, and `OpenAICompatAdapter` does not expose a tool or make gateway HTTP requests.

## Findings
| Finding | Confirmed/fixed/not reproduced/blocked | Evidence |
|---|---|---|
| GHA image build omits `ANTEX_INTERNAL_TOKEN` | **Confirmed (open)** | `.github/workflows/ci.yml:19-21` omits `ANTEX_INTERNAL_TOKEN`; `deploy/compose/docker-compose.yml:4` requires it (`:?`). Reproduced locally: `docker compose config -q` fails with 8 interpolation errors. |
| Missing `rg` reports clean secret scan | **Confirmed (open)** | `scripts/ci.sh:27-33` uses `if rg ...; then exit 1; else clean; fi`. Reproduced with `PATH="/usr/bin:/bin"`: `bash: rg: command not found`, exit code 127 falls into `else` ("clean"). |
| SBOM target/output & artifact retention | **Confirmed (open)** | `.github/workflows/ci.yml:22-26` targets `antex-gateway:0.3.0`, does not ensure `dist/sbom/` exists or verify non-empty output, and has no `actions/upload-artifact` step. |
| `openai_compat.py` has no gateway tool loop | **Confirmed (open)** | `services/eval-runner/adapters/openai_compat.py:101-151` sends a single `/v1/chat/completions` request with `gateway_url` in system prompt text only; no tool schema or HTTP calls to gateway. |
| Provider completion maps to Track C `PASS` | **Confirmed (open)** | `services/eval-runner/adapters/openai_compat.py:141` returns `status="PASS"` on HTTP 200; `services/eval-runner/harness.py:132-136` sets `auto_label = "PASS"` if any trial has `status == "PASS"`. |
| Gateway skips final `assert_agent_safe_body` | **Confirmed (open)** | `apps/gateway/main.py:333` calls `_sanitize_response_headers`, but `apps/gateway/main.py:412-413` serializes `agent_body` via `json.dumps(agent_body)` without calling `assert_agent_safe_body` from `libs/antex_core/enterprise_contract.py:92`. |
| `secure=True` cookies vs plain HTTP quickstart | **Confirmed (open)** | `apps/gateway/main.py:455` and `apps/control-api/main.py:249` hardcode `secure=True` while default Compose quickstart binds `http://127.0.0.1:9080` and `http://127.0.0.1:9443` without TLS. |
| Quickstart docs still describe `localStorage` | **Confirmed (open)** | `docs/DOCKER_QUICKSTART.md:62-66` and `docs/SECURITY_HARDENING_AND_CLEANUP.md:44` reference `localStorage.antexAdminToken`, whereas `apps/admin-ui/static/index.html` uses `/v1/auth/session` (verified by `tests/security/test_admin_ui_contract.py`). |
| Compose tags / version metadata still `0.3.0` | **Confirmed (open)** | `deploy/compose/docker-compose.yml` image tags (`0.3.0`), `README.md:3` (`v0.3.0`), `services/environment-engine/main.py:17` (`0.3.0`), `apps/control-api/main.py:159` (`0.3.1`), `deploy/packaging/VERSION`. |
| Management auth rate limit, proxy IP, `testclient` | **Confirmed (partially open)** | `apps/control-api/main.py:237` (`POST /v1/auth/session`) has no rate limiter; `_client_ip` (`line 119`) uses raw `request.client.host` without trusted-proxy resolution; `libs/antex_core/admin_session.py:45-47` embeds `if client_ip == "testclient": return True` in production auth logic. |

## Files changed
| Path | Change | Reason |
|---|---|---|
| `docs/phase-reports/PHASE_0_V041_REPORT.md` | Created | Phase 0 read-only audit report (no application code modified). |

## Tests and evidence
| Exact command/test | Result | Counts/output |
|---|---|---|
| `bash scripts/ci.sh` | **PASS** (local) | Schema: 5/5, Unit: 48/48, Security: 15/15, Secret scan: clean (`rg` present locally), `docker compose config -q`: OK. |
| `PATH="/usr/bin:/bin" bash -c 'if rg -n "AKIA" .; then echo "MATCH"; else echo "CLEAN_EXIT=$?"; fi'` | **Reproduced fail-open** | `bash: rg: command not found` -> `CLEAN_EXIT=127` |
| `ANTEX_ADMIN_TOKEN=ci-dummy ANTEX_CONFIG_SIGNING_KEY=ci-dummy docker compose -f deploy/compose/docker-compose.yml config -q` | **Reproduced GHA failure** | 8 interpolation errors: `required variable ANTEX_INTERNAL_TOKEN is missing a value`. |

## Security review
- Prior v0.4 work improved gateway fingerprints, session ownership, streaming limits, observable scoring, enterprise catalog, and admin UI session auth.
- Remaining high/critical gaps: fail-open secret scan, unvalidated final response body boundary, `Secure` cookie mismatch on HTTP loopback quickstart, non-interactive Track C evaluation, and unthrottled `/v1/auth/session` + production `testclient` CIDR bypass.

## Acceptance criteria
- [x] Branch/HEAD/working tree confirmed (`main` @ `a9b7553`).
- [x] All baseline findings revalidated with exact file/line evidence.
- [x] Missing `rg` and missing `ANTEX_INTERNAL_TOKEN` failures reproduced.
- [x] No application code modified in Phase 0.

## Not run / blocked
- **Docker image build & Syft SBOM generation:** NOT RUN in Phase 0 (audit-only; will run in Phase 1).
- **Live browser cookie-jar quickstart test:** NOT RUN in Phase 0 (will add automated cookie-jar integration tests in Phase 3).
- **Live autonomous AI-agent provider trials:** NOT RUN (requires operator-configured provider credentials; fake-provider + local gateway integration will be built in Phase 4).

## Recommendation
Proceed in operator priority order: Phase 1 (CI) -> Phase 4 (Autonomous Tool Loop) -> Phase 3 (Session/Cookie Modes) -> Phase 2 (Response Boundary) -> Phase 5 (Cross-Service Graph Consistency & Blind Eval) -> Phase 6 (Management Hardening & Release).
