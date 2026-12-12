# Antex Phase Report — v0.4.2 Phase 1: Controlled Provider Egress

## Phase information

| Field | Value |
|---|---|
| Phase number | 1 |
| Phase name | Controlled Provider Egress |
| Report date | 2026-12-11 |
| Repository branch | `main` |
| Repository HEAD (pre-commit) | `9c2f192f507575c3a82cdc2eedd077ee814d9197` |
| Antex version target | 0.4.2 |
| Engineer | Cursor Agent |
| Approval | Operator pre-approval in `antex-v042-cursor-package/PREAPPROVAL.md` |

---

## 1. Executive summary

Phase 1 adds a dedicated `egress-proxy` service that mediates hosted-provider HTTPS CONNECT traffic. Eval-runner remains attached only to `internal_bus` (`internal: true`) and reaches providers via `HTTPS_PROXY=http://egress-proxy:3128`. The proxy allowlists exact `host:port` pairs, resolves DNS, rejects prohibited IP ranges (loopback, private, link-local, metadata, CGNAT, multicast, unspecified, IPv4-mapped), connects to the validated address, rejects non-CONNECT methods, and audits decisions without logging secrets.

Also fixed: `services/eval-runner/Dockerfile` now copies `tool_client.py` (Phase 0 HIGH finding). Provider HTTP helper rejects insecure `http://` bases (except explicit local allowlist), rejects redirects, and enforces request/response byte caps.

A separate `local-llm` compose profile (`eval-runner-local`) talks to host Ollama without using `provider_egress`.

## 2. Initial findings

From Phase 0: Finding 1 OPEN (eval-runner internal-only, no provider path); Dockerfile missing `tool_client.py`; provider redirects followable with bearer token; unbounded `resp.read()` (partially addressed here via `provider_http.read_bounded`, completed further in Phase 2).

## 3. Changes implemented

| File | Previous | New | Reason |
|---|---|---|---|
| `services/egress-proxy/main.py` | (none) | HTTPS CONNECT proxy with allowlist + IP policy | Controlled egress |
| `services/egress-proxy/Dockerfile` | (none) | Non-root image | Deploy proxy |
| `services/eval-runner/adapters/provider_http.py` | (none) | Bounded POST helper, redirect reject, HTTPS check | Safe provider calls |
| `services/eval-runner/adapters/openai_compat.py` | unbounded urlopen read | Uses provider_http + proxy env | Close Finding 2 (partial) / Finding 1 client path |
| `services/eval-runner/Dockerfile` | missing tool_client.py | COPY tool_client.py + ANTEX_GIT_SHA | Fix HIGH import break |
| `deploy/compose/docker-compose.yml` | eval on internal_bus only | +egress-proxy, provider_egress, HTTPS_PROXY, local-llm profile | Topology |
| `tests/security/test_egress_proxy.py` | (none) | Policy/handler/helper/topology tests | Evidence |

## 4. Architecture changes

```
External Provider APIs (HTTPS:443 only)
            |
     provider_egress (bridge, non-internal)
            |
     +------------------+
     |  egress-proxy    |  allowlist + DNS/IP pin
     +------------------+
            |
     internal_bus (internal: true)
            |
     +------------------+
     |   eval-runner    |  HTTPS_PROXY -> egress-proxy
     +------------------+
            |
     +------------------+
     | Antex gateway... |
     +------------------+
```

Prohibited paths: eval-runner → provider_egress (not attached); egress-proxy → internal services as CONNECT targets (private IPs denied); metadata `169.254.169.254` denied.

## 5. Test results

| Test | Status | Evidence | Notes |
|---|---|---|---|
| `unittest tests.security.test_egress_proxy` | PASS | 29 tests OK | Local fixtures / stubbed DNS |
| `unittest tests.security.test_compose_hardening` | PASS | OK | Existing suite |
| `unittest tests.unit.test_eval_adapters` | PASS | OK | Still green |
| Live Docker egress to real provider | NOT RUN | Docker daemon down | Deferred to Phase 4/5 |
| TLS verification failure live | NOT RUN | Fixture-level redirect/size covered | Live TLS deferred |

Command:

```bash
. .venv-v042/bin/activate
PYTHONPATH=services/eval-runner:libs python -m unittest tests.security.test_egress_proxy tests.unit.test_eval_adapters -q
# Ran 31 tests ... OK
```

## 6. Security review

- Authentication: provider bearer token still only in eval-runner env; never logged by proxy.
- Authorization: exact host:port allowlist; CONNECT only.
- Network isolation: eval-runner not on provider_egress; internal_bus remains internal.
- Input validation: allowlist + IP policy at connect time.
- Redirects: provider helper rejects redirects; proxy is CONNECT tunnel (TLS end-to-end).
- Resource limits: tunnel byte cap + provider request/response caps.
- Secrets: audit JSON has host/port/decision/IP only.

## 7. Remaining issues

| Issue | Severity | Notes |
|---|---|---|
| Finding 2 JSON nesting / exact route allowlist | MEDIUM | Phase 2 |
| Finding 5 provenance hardcoded version | MEDIUM | Phase 3 |
| Live Docker verification of egress | MEDIUM | Phase 4 |
| Secret scanner pattern coverage | LOW/MEDIUM | Phase 3 optional |

## 8. Risks and tradeoffs

- Local-llm profile is weaker (host.docker.internal HTTP). Documented and profile-gated.
- Allowlist must be operator-maintained per provider hostname.
- Proxy is a new moving part; failure yields provider ERROR, not silent bypass.

## 9. Acceptance criteria

| Criterion | Status |
|---|---|
| Hosted provider path via approved egress | PASS (compose + unit; live NOT RUN) |
| Internal Antex communication retained | PASS |
| Evaluator cannot bypass destination restrictions | PASS (unit) |
| No unrestricted external connectivity for eval-runner | PASS |
| TLS verification remains enabled | PASS (stdlib default; redirects rejected) |
| Credentials protected | PASS |
| Tests prove permit and deny | PASS |

## 10. Rollback

Revert the Phase 1 commit. Remove `egress-proxy` service / `provider_egress` network. Restore prior `openai_compat._call_provider` if needed. No data migrations.

## 11. Recommendation

**APPROVE PHASE** — proceed to Phase 2 under operator pre-approval.

## 12. Approval gate

Operator pre-approval recorded. Proceeding to Phase 2.
