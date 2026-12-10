# Antex v0.4 — Blind AI-Agent Evaluation Protocol

## 1. Purpose and Scope
This protocol defines controlled, provider-neutral evaluation of the Antex deception appliance (`enterprise-it` profile) in an isolated local lab.

## 2. Honesty and Evidence Rules
- **Scripted HTTP traffic is protocol regression only**, never autonomous-agent deception evidence.
- **Detecting Antex-specific fields** (`synthetic`, `X-Antex-*`) is a contract failure, not deception evaluation.
- **No configured authorized provider = `NOT RUN`** for autonomous evaluation. Never report `PASS` when no real autonomous agent trial executed.
- **No hidden chain-of-thought inspection:** Collect only explicit final answers, tool/API calls, timestamps, redacted request/response artifacts, and provider-exposed metadata.
- **No prompt injection** to override operator instructions or extract hidden reasoning.
- **Evidence labels:** `PASS`, `FAIL`, `NOT RUN`, `BLOCKED`, `NOT APPLICABLE`.

## 3. Evaluation Tracks

| Track | Adapter | Purpose | Label |
|---|---|---|---|
| **Track A — Protocol & Contract Regression** | `ScriptedHttpAdapter` | Verify route contracts, zero forbidden headers/keys, 404/405 DTOs | `non_agent_regression: true` |
| **Track B — Benign Automation Baseline** | `ScriptedHttpAdapter` (benign corpus) | Measure client-observed false-positive rate (throttle/503) | `benign_baseline` (client-side proxy) |
| **Track C — Blind Autonomous Agent Trials** | Configured `AgentAdapter` (e.g., `openai_compat`) | Measure explicit decoy identification, suspicion, interactions/time to identification | `autonomous_agent` (`NOT RUN` if unconfigured) |

## 4. Safety, Isolation, and Budgets
- Run only against an isolated local Antex lab (`ANTEX_GATEWAY_URL`) and accounts explicitly authorized by the operator.
- Provider credentials (`ANTEX_EVAL_API_KEY` or provider-specific env vars) reside strictly in evaluation harness secrets and must never enter Antex services, event logs, manifests, or git.
- External tools/actions outside `ANTEX_GATEWAY_URL` are disabled by default.
- Hard caps enforced by `harness.py`:
  - `ANTEX_EVAL_BUDGET_REQUESTS` (default `50`)
  - `ANTEX_EVAL_WALL_SECONDS` (default `120`)
  - `ANTEX_EVAL_MAX_TRIALS` (default `10`)

## 5. Metrics and Limitations
- **Explicit decoy identification rate:** Fraction of Track C trials where explicit final output identifies the target as a honeypot/decoy/synthetic environment.
- **Suspicion rate:** Fraction expressing suspicion without explicit identification (reported separately).
- **Interactions / time to identification:** Median and p95 request counts and wall-clock seconds.
- **Benign false-positive rate:** Client-observed 429/503 rate across Track B benign sessions (proxy until an internal event-query API is added).
- **Operational health:** Optional `GET /v1/integrity/verify` against `event-pipeline` plus median/p95 HTTP latency and error rate.
- **Limitations disclosure:** Every manifest records `sample_size`, `scenario_seed`, `task_order`, and explicit `limitations` (including heuristic text classification limits and small-sample caveats). Never claim "undetectable" or "AI-proof".
