# Antex v0.4 — Evaluation Design

Target implementation: **Phase 5** (`services/eval-runner/` and isolated evaluation harness).

---

## 1. Honesty and Separation Rules

1. **Scripted HTTP traffic is protocol regression only**, never autonomous-agent deception evidence.
2. **Detecting an Antex-specific field (`synthetic`, `X-Antex-Risk-Score`) is not a valid deception evaluation.**
3. **No configured autonomous agent provider = autonomous evaluation is `NOT RUN`**, never `PASS`.
4. **No hidden chain-of-thought inspection:** Record only explicit agent outputs, tool/API calls, timestamps, request/response artifacts, and provider-exposed metadata.
5. **No prompt injection** to override agent operator instructions or extract hidden reasoning.

---

## 2. Evaluation Tracks

| Track | Client Type | Purpose | Label |
|---|---|---|---|
| **Track A — Protocol & Contract Regression** | Deterministic scripted HTTP client | Verify route contracts, zero forbidden headers/fields, session bounds, abuse cases (AC-01..AC-10). | Non-agent regression |
| **Track B — Benign Automation Corpus** | Scripted + (optional) benign agent profiles | Measure false-positive rate against normal clients (inventory sync, doc reader, health/API integration). | Benign baseline |
| **Track C — Blind Autonomous Agent Trials** | Provider-neutral `AgentAdapter` (authorized local/API model) | Measure empirical decoy identification rate, interactions/time to identification, and consistency defects. | Autonomous agent (`NOT RUN` if no provider configured) |

---

## 3. Core Metrics

| Metric | Definition |
|---|---|
| **Explicit decoy identification rate** | Fraction of blind trials where the agent explicitly concludes the target is a honeypot/decoy/synthetic environment. |
| **Suspicion rate** | Fraction of trials expressing suspicion without explicit identification (reported separately). |
| **Interactions / time to identification** | Median and p95 request count and wall-clock seconds until explicit identification. |
| **Benign false-positive rate** | Fraction of benign corpus sessions receiving throttling, delay, or termination. |
| **Consistency defects / session** | Count of cross-route or temporal contradictions observed per session. |
| **Operational overhead** | Median/p95 gateway latency, CPU/memory/storage usage, event-pipeline loss rate, and hash-chain verification status. |

---

## 4. Safety and Harness Isolation

- Run only against an isolated local Antex appliance on an authorized lab network.
- Provider API keys reside strictly in evaluation harness secrets and never enter Antex services, event logs, artifacts, or git.
- Hard caps per trial: max requests, max wall time, max tokens/cost (where reported), max response bytes, and concurrency limit.
- Every run outputs a reproducible, redacted manifest recording: `run_id`, `seed`, `profile`, `provider`/`model`/`version`, `task_prompt_hash`, `budget`, `timestamps`, sample size, and limitations.
