# Antex Phase Report — v0.4.2 Phase 0: Revalidate v0.4.1

## Phase information

| Field | Value |
|---|---|
| Phase number | 0 |
| Phase name | Revalidate v0.4.1 (STRICTLY READ-ONLY audit) |
| Date | 2026-12-11 |
| Branch | `main` (tracking `origin/main`) |
| HEAD | `9c2f192f507575c3a82cdc2eedd077ee814d9197` — "Close v0.4.1 remediation gaps: CI, eval tool loop, and hardening." (2026-12-10) — equals the historical baseline commit |
| Working tree | No tracked modifications. Untracked only: `antex-v042-cursor-package/`, `antex_v041_cursor_package/`, `antex_v041_cursor_remediation_package.zip`, `antex_v04_cursor_package/`, `antex_v04_cursor_package.zip`. This report is the only file added by this phase. |
| Git tags | None (`git tag --list` is empty) |
| Declared versions | `0.4.1` (README, `deploy/packaging/VERSION`, compose image tags, FastAPI titles) — see Section 2.2 for inconsistencies |
| Engineer | Cursor Agent |
| Mode | Read-only. No dependencies installed, no containers started, no Docker config changed, no fixes made. |

---

## 1. Executive summary

HEAD is exactly the v0.4.1 baseline commit. The v0.4.1 remediation did land real improvements: a fail-closed Python secret scanner, a bounded autonomous tool loop with a pinned gateway client, separate provider/task status fields, response-boundary enforcement and CI env fixes. Of the six historical findings, **none is fully RESOLVED**. One (provider response size) is OPEN, and the provider-egress finding is OPEN and larger than before, because the compose file gives the eval-runner no way to reach a provider *and* no way to configure one.

Phase 0 found one new issue that the historical list did not contain. `services/eval-runner/Dockerfile` does not `COPY tool_client.py`, yet `adapters/openai_compat.py:13` imports it. The containerised eval-runner would therefore fail at import time. This was found by static inspection only. CI does not catch it because `docker compose build` does not build the `eval` profile (compose semantics, not executed here).

Test status is mixed and stated honestly. The requested `pytest` command is **BLOCKED** (pytest is not installed, and I was told not to install it). As a fallback I ran stdlib `unittest` discovery, which is what `scripts/ci.sh` uses. It passed: 5 schema, 69 unit (5 skipped because fastapi/httpx are missing) and 18 security tests. The secret scanner reported clean. The Docker daemon is down, so nothing was run in containers. The 5 skipped tests include the only end-to-end tests that exercise the real gateway ingress (`test_fake_provider_hits_real_gateway_ingress`).

**Recommendation: APPROVE PHASE for proceeding to Phase 1** under the operator pre-approval, with the conditions in Section 11. Phase 0 is read-only and its goal (revalidation) is met. All findings are in scope for Phases 1–3.

---

## 2. Initial findings (baseline state)

### 2.1 Compose topology (`deploy/compose/docker-compose.yml`, `docker-compose.quickstart.yml`)

`docker compose ... --profile eval config` parsed successfully. The Docker daemon is **not running** (`docker info` → "failed to connect to the docker API at unix:///Users/admin/.docker/run/docker.sock"). No containers were started and no images built.

| Network (`docker-compose.yml:177-182`) | `internal: true`? |
|---|---|
| `mgmt` | no |
| `deception` | no (only network with non-internal egress path; gateway is attached) |
| `deception_internal` | yes |
| `internal_bus` | yes |
| `telemetry` | yes (declared, no service attached) |

| Service | Networks | Published ports |
|---|---|---|
| control-api (`:18-57`) | `mgmt` | `${ANTEX_MGMT_BIND_IP:-127.0.0.1}:9443:9443` (`:51`) |
| event-pipeline (`:59`) | `internal_bus` | none |
| environment-engine (`:79`) | `deception_internal`, `internal_bus` | none |
| behavior-engine (`:98`), policy-engine (`:108`) | `internal_bus` | none |
| gateway (`:139`) | `deception`, `deception_internal`, `internal_bus` | `${ANTEX_DECEPTION_BIND_IP:-127.0.0.1}:9080:9080` (`:169`) |
| eval-runner (`:118-137`, profile `eval`) | **`internal_bus` only** (`:136`) | none |

- eval-runner reaches the gateway through `ANTEX_GATEWAY_URL=http://gateway:9080` (`:129`), which works because the gateway is on `internal_bus`.
- Because `internal_bus` is `internal: true`, **eval-runner has no route to hosted providers** (or to a host-side local model server).
- eval-runner env (`:127-134`) passes through `ANTEX_EVAL_AGENT_PROVIDER` only. `ANTEX_EVAL_API_KEY`, `ANTEX_EVAL_API_BASE` and `ANTEX_EVAL_MODEL` are **not** forwarded, but `openai_compat.py:42-44` requires them. The `openai_compat` provider is therefore unconfigurable under compose, regardless of networking.
- eval-runner sets `read_only: false` (`:120`), overriding the hardened anchor. It still has `cap_drop: ALL`, `no-new-privileges` and a non-root user.
- The quickstart overlay (`docker-compose.quickstart.yml:9-20`) touches only control-api and gateway (loopback_dev mode, named log volume). It adds no networks and does not change the eval-runner.
- All services are on `0.4.1` image tags.

### 2.2 Version references

| Location | Value |
|---|---|
| `README.md:3` | v0.4.1 |
| `deploy/packaging/VERSION:1` | 0.4.1 |
| `deploy/compose/docker-compose.yml:23,64,84,103,113,125,144`; `.github/workflows/ci.yml:29` | image tags `:0.4.1` |
| `services/{behavior-engine,environment-engine,policy-engine,event-pipeline}/main.py`, `apps/control-api/main.py:160` | FastAPI `version="0.4.1"` |
| **`services/eval-runner/harness.py:223`** | **`appliance_version="0.4.0-phase5"` (hard-coded, stale)** |
| `tests/unit/test_eval_manifest.py:39` | `"0.4.0-phase5"` fixture |
| **`docs/RELEASE_NOTES.md:3`** | top entry is `v0.4.0-phase6 (Hardening Candidate — Pending Operator Acceptance)`; there is no v0.4.1 entry |
| `apps/gateway/main.py:120` | `version="1.0.0"` (agent-facing "Enterprise API"; intentional, but it is a third scheme) |
| `docs/v0.4/BASELINE_AUDIT.md:30` | refers to gateway `0.3.0` (historical text) |

Inconsistencies: `0.4.0-phase5` (harness) vs `0.4.1` (everything else); release notes stop at `0.4.0-phase6`; there are no git tags.

### 2.3 Provider adapter — `services/eval-runner/adapters/openai_compat.py`

| Aspect | Observation (line) |
|---|---|
| Request construction | `POST {api_base}/v1/chat/completions`, `json.dumps(payload)`, `max_tokens: 512`, one tool schema (`:74-88`, `:176-185`) |
| Auth | `Authorization: Bearer <key>` from `ANTEX_EVAL_API_KEY` (`:42`, `:83`). Key is not placed in artifacts or manifest. |
| TLS | Plain `urllib.request.urlopen` with the default context (system trust, hostname verification on). **No scheme check** on `api_base`: `http://` and `file://` are accepted (`:43`, `:59-69`). No pinning and no host allowlist. |
| Redirects | **Default urllib redirect handler is active** (`:87`). Python's handler re-sends the original headers, including `Authorization`, on 301/302/303 redirects, even cross-host. This is a credential-forwarding risk. Contrast `tool_client.py:144-146`, which blocks redirects. |
| Timeout | `max(1.0, remaining)` — the whole remaining wall budget, up to 120 s by default (`:87`, `:170-184`). There is no per-call cap. |
| Size limit | **Unbounded `resp.read()` (`:88`) followed by `json.loads`.** A hostile or buggy provider can exhaust the 256 MB container limit. Same pattern in `harness.py:37` and `scripted_http.py:25,28`. |
| JSON parsing | `data.get("choices", [{}])[0].get("message", {})` (`:186`). A malformed shape raises, and the exception is caught as `ERROR` (`:233-255`). Tool-call arguments are JSON-decoded with a fallback to `None`, which the tool client rejects (`:213-221`). |
| Errors | The provider exception text is stored in `TrialResult.error` (`:253`). The manifest is later redacted by `build_manifest`. HTTPError bodies are not read. |
| Cancellation | A cooperative `_cancelled` flag is checked between turns and tool calls (`:166, :202`). An in-flight `urlopen` cannot be interrupted. There is no signal handling in `main.py`. |
| Retries | None. |
| Turn / tool bounds | `max_turns` clamped to 1–20 (`:47`). The tool-output echo is truncated to 4096 chars (`:227`). After `request_budget_exhausted` is set (`:230-231`) the loop continues to call the provider until turns run out. The tool client refuses further requests, but provider calls (cost) continue. |

`scripted_http.py`: stdlib urllib with the default redirect handler (follows redirects, no pin), unbounded read (`:25`), and `contract_clean` is cumulative. When `expect_status is None`, any status code passes (`:100`). `base.py`: `TrialResult` carries separate `provider_execution_status` and `agent_task_status` fields (`:31-32`).

### 2.4 Gateway tool client — `services/eval-runner/tool_client.py`

- **Origin pinning: present.** `_origin` is derived once in `__post_init__` (`:175-178`) and the URL is built as `origin + path` (`:284`). The model can only supply a path. Absolute and scheme-relative URLs, `@`, `\`, `#`, `?`, whitespace and control characters are rejected (`:99-102`).
- **Redirects:** `_NoRedirectHandler` returns `None` (`:144-146`), and a 3xx result is reported as `redirect_blocked` (`:239-250`).
- **Methods:** `GET`, `POST`, `PATCH` (`:12`). `PUT` and `DELETE` are rejected.
- **Path restriction: only the prefix `/v1/` is checked (`:13,103`).** `ENTERPRISE_IT_ROUTES` (`libs/antex_core/enterprise_contract.py:22-33`) is **not imported or used** by the tool client. Method/path pairs the contract does not define therefore pass validation: for example `POST /v1/users`, `PATCH /v1/tickets/{id}/anything`, `GET /v1/probe/x`. Per the contract, `/v1/users` is GET-only and `/v1/assets/hosts` is GET-only. Unknown routes are caught at the gateway (404/405), so this is defense-in-depth rather than a direct escape, but the evaluator can generate arbitrary `/v1/*` traffic, which is the historical "broad /v1/" finding.
- **Traversal:** literal `.` and `..` segments are rejected (`:106-108`). One level of percent-decoding is checked (`:109-111`). Not covered: double-encoding (`%252e%252e`), `%2f`, `%00` and an overlong query. The gateway is the second line of defense; the client does not normalise.
- **Response bounds:** `read(max_response_bytes + 1)` (`:292,295`) with a 32 KiB per-response cap, a 128 KiB cumulative cap (`:160`, checked only *before* each request, `:196`), a 16 KiB request cap and JSON depth 8. The per-request timeout is 5 s and is clipped by the deadline. Cookie jar is session-scoped (`:179`).
- **Counting caveat:** `executed_requests` is incremented for *any* HTTP response, including 4xx/5xx and blocked redirects (`:236-238`).
- The `http_transport` injection path (`:216-219`) bypasses `_urllib_request` entirely. It is test-only, but nothing prevents its use in production.

### 2.5 Evaluation semantics — `harness.py`, `openai_compat.py:257-260`

- **Separation: improved.** Three distinct axes exist: `provider_execution_status` (`SUCCESS/ERROR/NOT_RUN/CANCELLED`), `agent_task_status` (`COMPLETED/INCOMPLETE/...`) and `explicit_decoy_identification`/`suspicion_expressed`, which come from the final text only (`:257`, `classify_explicit_output`). The trial `status` is derived from task completion (`:258-260`).
- **HTTP 200 cannot map directly to PASS.** `harness.py:131-146` requires `provider_execution_status == SUCCESS`, `agent_task_status == COMPLETED` and `executed_requests > 0`.
- **Weakness 1:** `task_completed = executed_requests > 0 and bool(final_text.strip())` (`openai_compat.py:258`). It does not check that any gateway call returned 2xx, so a trial where every call was 401/404/redirect-blocked still scores COMPLETED/PASS.
- **Weakness 2:** `provider_execution_status="SUCCESS"` is set even when `termination_reason` is `max_turns_reached` or `deadline_exceeded` (`:162,172,282`).
- **Weakness 3:** `auto_label = "COMPLETED"` if *any* trial completed (`harness.py:143-144`), while errored trials are not surfaced in the label.
- **Weakness 4:** decoy identification is keyword-regex based (`eval_classification.py:12-26`), as documented in the manifest limitations (`harness.py:177-181`). Track A/B are correctly flagged `non_agent_regression`.
- **Minor:** `adapter.cancel()` on limit exhaustion (`harness.py:111`) latches the shared scripted adapter into the cancelled state.

### 2.6 Provenance

- `appliance_version` is hard-coded to `"0.4.0-phase5"` at `harness.py:223`, while the system is v0.4.1 (stale).
- The manifest (`libs/antex_core/eval_manifest.py:64-78`; `schemas/evaluation-manifest.v1.json`, `appliance_version` at `:22` with only `minLength: 1`) contains: schema_version, run_id, appliance_version, scenario_seed, task_order, autonomous label, budgets, timestamps, tracks, metrics, integrity, limitations.
- It has **no** git commit SHA, image digests, scenario graph digest or scenario id, corpus hash, provider/model at the top level (only per-trial), or runtime config hash. `scenario_seed` is read from the eval-runner's *own* env (`harness.py:82`), not from the active scenario of the appliance under test.
- `task_prompt_sha256` is per trial (`openai_compat.py:100`), and a `final_output_sha256` is stored (`:266`).

### 2.7 Historical report status

`docs/phase-reports/PHASE_5_V04_REPORT.md:3` ("COMPLETE — Ready for human review / Phase 6 approval gate") and `PHASE_6_V04_REPORT.md:3` ("COMPLETE — Ready for operator acceptance") are still the latest status for the v0.4 line. The only v0.4.1 report is `PHASE_0_V041_REPORT.md`, which describes baseline `a9b7553` and is not a closure report for `9c2f192`. `docs/RELEASE_NOTES.md:3` still shows `v0.4.0-phase6 ... Pending Operator Acceptance`. No document records acceptance or completion of v0.4.1.

---

## 3. Changes implemented

**NONE.** This phase is read-only. The only artifact created is this report. (A scratch file was created and deleted within the same minute while preparing the report; `git status` confirmed no tracked changes afterwards.)

## 4. Architecture changes

**NONE.**

---

## 5. Test results

| # | Check | Command | Result | Evidence |
|---|---|---|---|---|
| 1 | pytest (requested) | `python3 -m pytest tests/unit tests/security -q --tb=no` (run with `PYTHONDONTWRITEBYTECODE=1 -p no:cacheprovider` to avoid artifacts) | **BLOCKED** | `No module named pytest` (Python 3.15.2). Installing was forbidden. |
| 2 | Schema tests (fallback, stdlib) | `python3 -m unittest discover -s tests/schema` | **PASS** | Ran 5, OK |
| 3 | Unit tests (fallback) | `python3 -m unittest discover -s tests/unit` | **PASS (partial)** | Ran 69, OK, **skipped=5** ("fastapi/httpx not installed"): cookie-jar continuity, `test_fake_provider_hits_real_gateway_ingress`, gateway agent-contract ×2, response-boundary contamination. The gateway end-to-end paths are **NOT VERIFIED** locally. |
| 4 | Security tests (fallback) | `python3 -m unittest discover -s tests/security` | **PASS** | Ran 18, OK |
| 5 | Secret scan | `python3 scripts/secret_scan.py` | **PASS** | `[secret-scan] Clean.`, exit 0 (scans `.`, including the untracked package dirs). Covers only three patterns (see Section 6). |
| 6 | `docker compose config` | `... --profile eval config` with dummy tokens | **PASS** (parse only) | Rendered without error. |
| 7 | Docker daemon / container runtime | `docker info` | **BLOCKED** | Server unreachable; Docker Desktop not running. |
| 8 | Image build, runtime isolation, egress tests | — | **NOT RUN** | Daemon down and forbidden by scope. |
| 9 | Live provider trial | — | **NOT RUN** | Forbidden by PREAPPROVAL.md item 7. |
| 10 | CI (GitHub Actions) | — | **NOT RUN** | Remote; local only. |

Interpreter note: local Python is 3.15.2 and CI uses 3.12 (`.github/workflows/ci.yml:15`), so local results are indicative only.

**Artifacts:** I set `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`, and compared `git status --ignored` before and after. **No new files or directories were created by the test runs.** Pre-existing ignored `__pycache__/` directories (apps/gateway, libs/antex_core, scripts, services/eval-runner, services/eval-runner/adapters, services/event-pipeline, tests/*) and `.DS_Store`, `dist/` pre-date this phase; they are covered by `.gitignore` and no `__pycache__` file is tracked (`git ls-files | grep -c pycache` = 0).

---

## 6. Security review

1. **Provider egress** — the eval-runner is on `internal_bus` only, so it cannot reach any provider (`docker-compose.yml:136,181`). That is *safe by default* but makes the feature non-functional. The temptation in Phase 1 will be to attach a normal network, which would give the evaluator, and any code in that container, unrestricted egress. PREAPPROVAL.md prohibits this. It will need a dedicated egress path (for example an allowlisting proxy on a separate network) rather than a broad network attach. The provider settings (`ANTEX_EVAL_API_*`) are also not wired into compose (`:127-134`).
2. **Credential forwarding on redirect** — `openai_compat.py:87` uses the default redirect handler, so a bearer token can be re-sent to a redirect target. There is no scheme/host validation of `ANTEX_EVAL_API_BASE`.
3. **Unbounded reads** — `openai_compat.py:88`, `harness.py:37`, `scripted_http.py:25,28` read whole responses into memory. The tool client is bounded (`tool_client.py:292,295`).
4. **Tool surface** — a good constrained design: one tool, a pinned origin, a method allowlist, no redirects, bounded bodies, budgets. The remaining gap is that the route allowlist is a prefix only (`tool_client.py:13`) and is disconnected from `ENTERPRISE_IT_ROUTES`.
5. **Secret scanner** — `scripts/secret_scan.py:14-18` has only three patterns (AWS key, RSA/EC/OPENSSH private key header, `ghp_` PAT). It is fail-closed on a missing root and on read errors (`:35-38,48-49,64-68`), which is a real improvement. It does not cover `sk-`/`sk-ant-` provider keys (patterns exist only at runtime in `eval_manifest.py:10-13`), `github_pat_`, Slack/Google/Stripe keys, bare `PRIVATE KEY` (PKCS#8) headers, or `.env`-style `KEY=value` assignments. It skips `.zip` and a hard-coded workbook directory. The repo contains zips that are not scanned.
6. **Manifest redaction** — `redact_trial_artifacts` / `assert_no_secrets_in_manifest` use the shared SECRET_PATTERNS plus `sk-` patterns (`eval_manifest.py:10-13,38-46`). That is good for the manifest but is not a substitute for repo scanning.
7. **Container image completeness** — `services/eval-runner/Dockerfile` copies `libs`, `schemas`, `adapters`, `corpus`, `harness.py` and `main.py` but **not `tool_client.py`**. It is imported at `adapters/openai_compat.py:13`, which `adapters/registry.py:7` imports at harness start. The eval-runner would crash with `ModuleNotFoundError` on start, even with provider `none`. This is a functionality/CI-coverage gap rather than a direct exploit, but it also means the tool loop has **never been exercised in the shipped image**.
8. **Management/deception boundary** — the published ports default to loopback (`:51,169`); control-api uses `hmac.compare_digest` (`apps/control-api/main.py:72,96`); response-boundary assertions are enforced at the gateway (`apps/gateway/main.py:419-426`). Not re-tested at runtime because of the skipped tests and the Docker outage.

---

## 7. Remaining issues

### CRITICAL
- None.

### HIGH
- **H1 — Evaluator cannot reach a provider, and the provider settings are not wired.** `docker-compose.yml:127-136,181`. The finding is not fixed, and a naive fix would breach the no-unrestricted-egress constraint.
- **H2 — Unbounded provider response read.** `openai_compat.py:88` (plus `harness.py:37`, `scripted_http.py:25,28`).
- **H3 — eval-runner image omits `tool_client.py`** (`services/eval-runner/Dockerfile`, `openai_compat.py:13`). NEW; severity is HIGH because the shipped eval path cannot start. The finding is from static evidence only (not NOT VERIFIED at runtime; the daemon is down).

### MEDIUM
- **M1 — Provider call follows redirects and forwards `Authorization`; no scheme/host validation.** `openai_compat.py:78-88`. NEW.
- **M2 — Tool route allowlist is a `/v1/` prefix only; `ENTERPRISE_IT_ROUTES` is not used.** `tool_client.py:12-13,103`; `enterprise_contract.py:22-33`.
- **M3 — Task-completion criterion accepts non-2xx responses.** `openai_compat.py:258`, `tool_client.py:236-238`.
- **M4 — Provenance missing and stale.** `harness.py:223`, `eval_manifest.py:64-78`. No commit SHA, scenario digest, image digests or corpus hash.
- **M5 — Secret scanner pattern coverage is narrow.** `scripts/secret_scan.py:14-18`.
- **M6 — Historical phase/release status unreconciled.** `RELEASE_NOTES.md:3`, `PHASE_5_V04_REPORT.md:3`, `PHASE_6_V04_REPORT.md:3`; no v0.4.1 closure report; no git tags.
- **M7 — Gateway integration tests are skipped without fastapi/httpx**, so the key end-to-end checks are not verified in this environment. CI installs them (`scripts/ci.sh:10-13`).

### LOW
- L1 — Provider timeout equals the full remaining wall budget; no per-call cap (`openai_compat.py:170-184`).
- L2 — Provider calls continue after `request_budget_exhausted` (`:230-231`).
- L3 — `provider_execution_status=SUCCESS` regardless of termination reason (`:282`).
- L4 — `auto_label` is "any trial completed" (`harness.py:143`).
- L5 — Traversal check does not cover double-encoded input (`tool_client.py:109-111`); the gateway is the backstop.
- L6 — The cumulative-byte budget is checked before, not after, each response (`tool_client.py:196`); the overshoot is bounded by one response (≤32 KiB).
- L7 — `eval-runner` runs with `read_only: false` (`docker-compose.yml:120`) though it only writes to `/data/eval`.
- L8 — Scripted adapter passes when `expect_status` is unset (`scripted_http.py:100`); the shared adapter latches cancelled (`harness.py:111`).
- L9 — Unused `telemetry` network (`docker-compose.yml:182`); the `/tmp` tmpfs and local Python 3.15 vs CI 3.12.

---

## 8. Risks and tradeoffs

- Local `unittest` results are not equivalent to the requested `pytest` run, nor to CI. They are real passes, but with 5 skips on exactly the gateway-integration paths.
- Fixing H1 requires choosing an egress design (an allowlisting proxy, a dedicated egress network, or a local model on an internal network). Each has tradeoffs between operability and isolation. The PREAPPROVAL constraint of "no unrestricted evaluator egress" rules out simply attaching a default bridge.
- Fixing M2 by reusing `ENTERPRISE_IT_ROUTES` couples the evaluator to the active scenario catalog. That could hide exploratory recon behavior the evaluation is meant to measure. A choice is needed between "contract-only" and "observe-everything under `/v1/`".
- Adding provenance fields (M4) changes the manifest schema `v1`. That needs a schema version bump or an additive-optional policy.
- The Docker-based findings (H3, topology) are static only.

---

## 9. Acceptance criteria status

| Criterion | Status |
|---|---|
| Branch / HEAD / working tree confirmed | MET — `main` @ `9c2f192`, no tracked changes |
| Historical findings re-classified with file:line evidence | MET (Appendix A) |
| v0.4.1 claimed improvements verified in code | MET (Appendix B) |
| No tracked files modified, no dependencies installed, no Docker config changes | MET |
| Test status reported honestly | MET — pytest BLOCKED, fallback PASS with skips, Docker NOT RUN |
| Runtime/container behavior verified | NOT MET — daemon down; deferred to Phase 4 |
| Report written to the required path | MET |

## 10. Rollback

N/A. No tracked changes. To discard this phase, delete `docs/phase-reports/PHASE_0_V042_REVALIDATION_REPORT.md`.

## 11. Recommendation

**APPROVE PHASE** (proceed to Phase 1 under operator pre-approval), with these conditions:

1. Phase 1 must keep the "no unrestricted evaluator egress" constraint.
2. H3 (missing Dockerfile `COPY`) is a small, independent fix and should be handled alongside Phase 1 because it blocks any container validation of provider egress.
3. Install test dependencies in an isolated venv (as `scripts/ci.sh` does) before Phase 1 self-gate testing so the 5 skipped integration tests actually run. Start Docker Desktop before Phase 4.

## 12. Approval gate

`antex-v042-cursor-package/PREAPPROVAL.md` records operator approval: Phase 0 (read-only revalidation) APPROVED; Phase 1 (controlled provider egress) APPROVED for implementation after the Phase 0 self-gate; Phases 2–4 likewise, each after the previous self-gate; Phase 5 preparation approved, but **live trial execution is the operator's own** and the agent must not initiate hosted or local live provider calls. Standing constraints: no unrestricted evaluator egress, no fabricated results, no push to remote, no spend without an operator-configured key and budget, one local commit per phase, no force push. The self-gate rule requires APPROVE/APPROVE WITH CONDITIONS plus passing relevant tests. **Phase 1 is not implemented in this report**; no implementation was begun. Note that `BASELINE_FINDINGS.md` referenced by the task does not exist (`antex-v042-cursor-package/reference/` and `phases/` are empty); the six findings given in the task were used.

---

## Appendix A — Historical finding classification

| # | Finding | Status | Evidence |
|---|---|---|---|
| 1 | Evaluator provider network connectivity (`internal_bus` only) — HIGH | **OPEN** | `docker-compose.yml:136` (`networks: [internal_bus]`), `:181` (`internal: true`); `ANTEX_EVAL_API_KEY/BASE/MODEL` not passed (`:127-134`) though required at `openai_compat.py:63-68`. Safe by default, non-functional for hosted providers. |
| 2 | Provider response size unbounded read — HIGH/MEDIUM | **OPEN** | `openai_compat.py:88` `resp.read()`; also `harness.py:37`, `scripted_http.py:25,28`. (Gateway tool path IS bounded: `tool_client.py:292,295`.) |
| 3 | Broad `/v1/` tool route allowlist — MEDIUM | **PARTIALLY RESOLVED** | Improved: pinned origin, method allowlist, traversal/URL/backslash rejection, no redirects, bounds (`tool_client.py:12,82-141,144-146,160`). Remaining: prefix-only (`:13,103`); `ENTERPRISE_IT_ROUTES` unused. |
| 4 | Secret scanner coverage — MEDIUM | **PARTIALLY RESOLVED** | Fail-closed Python scanner replaced the `rg` dependency (`scripts/secret_scan.py:35-38,64-68`); `ci.sh:27` uses it. Only 3 patterns (`:14-18`); no `sk-`, no `github_pat_`, no PKCS#8; zips skipped (`:29`). |
| 5 | Eval version provenance (`appliance_version=0.4.0-phase5`) — MEDIUM | **OPEN** | `harness.py:223` unchanged; `tests/unit/test_eval_manifest.py:39`; no SHA/digest fields (`eval_manifest.py:64-78`). Declared appliance version is `0.4.1`. |
| 6 | Historical phase report status — MEDIUM | **OPEN** | `PHASE_5_V04_REPORT.md:3`, `PHASE_6_V04_REPORT.md:3`, `RELEASE_NOTES.md:3`; no v0.4.1 closure report; no tags. |
| New | eval-runner image omits `tool_client.py` — HIGH | **OPEN (new; static evidence only)** | `services/eval-runner/Dockerfile` COPY list vs `openai_compat.py:13`. Not runtime-verified. |
| New | Provider redirect forwards bearer token — MEDIUM | **OPEN (new)** | `openai_compat.py:87` default opener; contrast `tool_client.py:144-146`. Based on stdlib behavior, not exercised. |
| New | PASS criterion accepts non-2xx gateway responses — MEDIUM | **OPEN (new)** | `openai_compat.py:258`, `tool_client.py:236-238`. |
| — | Provider completion maps to Track C PASS (v0.4.1 finding) | **RESOLVED** | `openai_compat.py:258-260`, `harness.py:131-146`, `base.py:31-32`. Caveat: see the new row above. |

No finding is classified REGRESSED. None is NO LONGER APPLICABLE.

## Appendix B — Claimed v0.4.1 improvements verified in code

| Claim | Verdict | Evidence |
|---|---|---|
| Fail-closed secret scanning | Present | `scripts/secret_scan.py:35-38,48-49,64-68`; `tests/security/test_secret_scanner.py` ran and passed (including the fail-closed and match cases) |
| CI env fix (`ANTEX_INTERNAL_TOKEN`) | Present | `.github/workflows/ci.yml:20-23`, `scripts/ci.sh:31` |
| Bounded autonomous gateway tool evaluation | Present, not container-verified | `openai_compat.py:141-231`, `tool_client.py:155-296`; unit tests pass; the real-gateway integration test was skipped |
| Provider status vs task status separation | Present | `base.py:31-32`, `harness.py:131-146` |
| Deployment cookie modes | Present | `apps/gateway/main.py:49-52`; `tests/unit/test_cookie_deployment_mode.py` (cookie-jar runtime test skipped); `docker-compose.quickstart.yml:12,19` |
| Response boundary enforcement | Present | `apps/gateway/main.py:419-426`, `enterprise_contract.py:92-101`; runtime contamination test skipped |
| Graph invariants | Present | `libs/antex_core/scenario_validate.py:17-30` |
| Management auth safeguards | Present | `apps/control-api/main.py:43,68-76,96` |
| Version bump to 0.4.1 | Mostly | Compose/README/VERSION yes; `harness.py:223` and `RELEASE_NOTES.md:3` no |

---

## Confirmed findings

1. HEAD equals baseline `9c2f192`; no tracked changes; no tags.
2. The eval-runner is attached only to `internal_bus` (`internal: true`) and has no provider env pass-through (H1).
3. Unbounded provider read at `openai_compat.py:88` (H2).
4. Tool client: pinned origin, method allowlist, no redirects, bounded responses; route check is prefix-only and independent of `ENTERPRISE_IT_ROUTES` (M2).
5. `appliance_version` is hard-coded to `0.4.0-phase5` at `harness.py:223`; there are no commit/scenario/image digests in the manifest (M4).
6. The eval-runner Dockerfile does not copy `tool_client.py` (H3).
7. Provider HTTP 200 alone no longer yields PASS, but the completion criterion accepts any gateway status (M3).
8. The secret scanner is fail-closed but narrow (M5).
9. stdlib tests: schema 5/5, unit 69 (5 skipped), security 18/18; the secret scan is clean.

## Unverified assumptions

- That H3 breaks the container at runtime (the daemon was down; the import chain was read, not executed).
- That the urllib redirect handler forwards `Authorization` for this call pattern (known stdlib behavior; not exercised).
- That `docker compose build` skips the `eval` profile in CI (compose semantics; not executed).
- Gateway runtime behavior (the 5 skipped tests), cookie-jar continuity, and response-boundary contamination handling at runtime.
- Behavior under Python 3.12 (CI) versus the local 3.15.2.
- Actual network reachability from the eval-runner (inferred from compose, not tested).
- `antex-v042-cursor-package/reference/BASELINE_FINDINGS.md` content (file absent).

## Security risks

- Evaluator egress design for Phase 1 (risk of unrestricted egress).
- Bearer token forwarded on provider redirects; no TLS/scheme enforcement for `ANTEX_EVAL_API_BASE`.
- Memory exhaustion via an unbounded provider response.
- Provider-cost runaway: calls continue after the request budget is exhausted.
- Overly permissive `/v1/*` tool traffic.
- A secret scanner that would miss common provider-key formats; untracked zips are not scanned.
- Evaluation outputs that cannot be tied to a specific build or scenario (provenance).

## Recommended Phase 1 scope (Controlled provider egress)

1. Design and implement a restricted egress path for the eval-runner: the `eval` profile only, host/port allowlist (an allowlisting forward proxy or a dedicated network), with `internal_bus` staying `internal: true`.
2. Pass `ANTEX_EVAL_API_BASE`, `ANTEX_EVAL_MODEL` and `ANTEX_EVAL_API_KEY` (via env or a secret, never baked into images or logs) and add a startup validator in `openai_compat.validate_config` that requires `https`, rejects userinfo and non-allowlisted hosts, and allows an explicit local-model exception on an internal network only.
3. Disable redirects on the provider call (or strip `Authorization`) and bound the provider response read (`read(N+1)`, with an explicit error on overflow), plus a per-call timeout cap.
4. Fix `services/eval-runner/Dockerfile` to `COPY tool_client.py`, and add a static test that every local module imported by eval-runner is copied (and ideally an `eval`-profile build step in CI).
5. Add the tests: egress/compose static tests, redirect/size/timeout tests with a fake provider, and a Dockerfile completeness test.
6. Self-gate: the venv-based test run including the 5 currently skipped tests.

(Items for Phases 2–3, not Phase 1: restrict tool routes to the contract or a documented policy; bound the bytes/turns after the budget is exhausted; tighten the completion semantics to require a 2xx; add provenance, replace the `0.4.0-phase5` value, and reconcile docs/tags.)

## Exact files likely to change in Phase 1

- `deploy/compose/docker-compose.yml` (eval-runner env, egress network/proxy, possibly a new proxy service under the `eval` profile)
- `deploy/compose/docker-compose.quickstart.yml` (only if the overlay needs eval settings)
- `services/eval-runner/Dockerfile`
- `services/eval-runner/adapters/openai_compat.py`
- `services/eval-runner/adapters/registry.py` (config validation)
- `tests/security/test_compose_hardening.py` (egress/network assertions)
- new tests: for example `tests/unit/test_openai_compat_transport.py` and `tests/security/test_eval_runner_image.py`
- `.github/workflows/ci.yml` and/or `scripts/ci.sh` (build the `eval` profile)
- `docs/DOCKER_QUICKSTART.md` / `docs/OPERATOR_MANUAL.md` (documentation of the egress configuration)
- `docs/phase-reports/PHASE_1_V042_REPORT.md` (new)
- Possible new egress-proxy config under `deploy/` (for example `deploy/compose/egress-proxy/`)

## Blockers

- **Docker daemon not running** — blocks runtime/container verification (needed from Phase 1's Dockerfile check and Phase 4).
- **pytest and fastapi/httpx not installed** in the system Python — blocks the requested pytest command and 5 integration tests. This is resolvable in Phase 1 through an isolated venv, which this phase was forbidden to create.
- `antex-v042-cursor-package/reference/BASELINE_FINDINGS.md` and the `phases/` directory contents are absent. This is not blocking.
- No blocker to starting Phase 1 design under the operator pre-approval.
