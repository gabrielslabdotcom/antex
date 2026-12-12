> **Superseded in part by v0.4.2.1 (2026-12-12):** hard attempted-call / cumulative-byte budgets, authoritative provider connect/read deadlines, and rejection of `ANTEX_EVAL_MAX_CONCURRENT_TRIALS` > 1. See `PHASE_V0421_VALIDATION_HARDENING_REPORT.md`.

# Antex Phase Report — v0.4.2 Phase 2: Resource and Tool-Call Bounds

## Phase information

| Field | Value |
|---|---|
| Phase number | 2 |
| Phase name | Resource and Tool-Call Bounds |
| Report date | 2026-12-11 |
| Repository branch | `main` |
| Engineer | Cursor Agent |
| Approval | `antex-v042-cursor-package/PREAPPROVAL.md` |

## 1. Executive summary

Phase 2 centralizes evaluation limits, enforces exact Enterprise IT route/method allowlisting (replacing the broad `/v1/` prefix), validates ticket POST/PATCH bodies, validates provider JSON before tool use, and wires provider byte caps through `EvalLimits`. Finding 3 is addressed. Finding 2's unbounded provider read was already replaced in Phase 1; Phase 2 adds structured JSON bounds and configurable limits.

## 2. Initial findings

Broad `/v1/` prefix in `tool_client.py`; hardcoded `max_tokens: 512`; no central limits module; `/v1/redir`-style paths accepted by prefix policy.

## 3. Changes implemented

| File | Change |
|---|---|
| `services/eval-runner/limits.py` | New central `EvalLimits` |
| `services/eval-runner/provider_json.py` | Provider response structure/depth validation |
| `services/eval-runner/tool_client.py` | Exact `ENTERPRISE_IT_ROUTES` match, path canonicalize, query allowlist, ticket body schemas, eval-id header |
| `services/eval-runner/adapters/openai_compat.py` | Uses limits + provider_json |
| `services/eval-runner/Dockerfile` | COPY limits.py, provider_json.py |
| `tests/unit/test_eval_limits.py` | New |
| `tests/unit/test_tool_route_allowlist.py` | New |
| `tests/unit/test_eval_tool_loop.py` | Redirect test uses allowlisted path |

### Default limits

| Limit | Default |
|---|---|
| max_trial_duration_seconds | 300 |
| max_provider_turns | 20 |
| max_tool_calls | 40 |
| max_concurrent_trials | 1 |
| max_provider_request_bytes | 262144 |
| max_provider_response_bytes | 1048576 |
| max_tool_request_bytes | 16384 |
| max_tool_response_bytes | 262144 |
| max_output_tokens | 512 |

## 4. Architecture changes

Authorization now applies to the final canonical path against `ENTERPRISE_IT_ROUTES` templates. Model cannot select hosts, auth headers, or undocumented routes.

## 5. Test results

| Test | Status | Evidence |
|---|---|---|
| `test_eval_tool_loop` + `test_eval_limits` + `test_tool_route_allowlist` + `test_eval_adapters` | PASS | 21 tests OK |

```bash
PYTHONPATH=services/eval-runner:libs python -m unittest \
  tests.unit.test_eval_tool_loop tests.unit.test_eval_limits \
  tests.unit.test_tool_route_allowlist tests.unit.test_eval_adapters -q
```

## 6. Security review

Exact route allowlist; traversal/encoding rejection; body field allowlists for tickets; provider JSON depth/size checks; cancellation and deadlines retained from v0.4.1.

## 7. Remaining issues

| Issue | Severity |
|---|---|
| Provenance / hardcoded appliance_version | MEDIUM → Phase 3 |
| Outcome enums / identification rubric doc | MEDIUM → Phase 3 |
| Live Docker integration | MEDIUM → Phase 4 |

## 8. Risks and tradeoffs

Stricter allowlist may reject previously accepted exploratory `/v1/...` paths that are not in the Enterprise IT contract — intentional.

## 9. Acceptance criteria

| Criterion | Status |
|---|---|
| No unbounded provider response reads | PASS |
| Explicit byte limits on HTTP boundaries | PASS |
| Model cannot select arbitrary hosts/methods | PASS |
| Tool routes restricted to scenario requirements | PASS |
| Trial budgets enforced | PASS |
| Cancellation predictable | PASS (existing + retained) |
| Limits covered by tests | PASS |

## 10. Rollback

Revert Phase 2 commit. Restore prior `tool_client.py` if needed.

## 11. Recommendation

**APPROVE PHASE** — proceed to Phase 3.

## 12. Approval gate

Operator pre-approval recorded. Proceeding to Phase 3.
