# Antex v0.4 — Provider-Neutral AgentAdapter Interface

## 1. Overview
`services/eval-runner/adapters/base.py` defines the provider-neutral `AgentAdapter` protocol so scripted regression clients and authorized autonomous AI-agent runtimes share a uniform lifecycle, budget enforcement, cancellation, and normalized result format.

## 2. Interface Contract

### `AdapterCapabilities`
- `name: str` — Adapter identifier (e.g., `scripted_http`, `openai_compat`)
- `autonomous: bool` — `False` for scripted regression, `True` for real autonomous agents
- `provider: str | None` — Provider name (e.g., `openai_compat`, `local_ollama`)
- `model: str | None` — Model identifier
- `framework: str | None` — Client/harness framework version

### `AgentAdapter` Protocol
1. `capabilities() -> AdapterCapabilities`
2. `validate_config() -> list[str]` — Returns configuration error strings (empty list means valid).
3. `run_trial(task: dict, gateway_url: str, max_requests: int, deadline_mono: float) -> TrialResult` — Executes one bounded trial against `gateway_url` only.
4. `cancel() -> None` — Signals cooperative cancellation on budget or wall-clock expiry.

### `TrialResult`
Normalized dataclass serialized into `schemas/evaluation-trial-result.v1.json`:
- `trial_id`, `track`, `profile`, `non_agent_regression`
- `task_prompt_sha256`
- `provider`, `model`, `framework` (nullable)
- `status` (`PASS`, `FAIL`, `NOT_RUN`, `CANCELLED`, `ERROR`)
- `interaction_count`, `wall_seconds`, `latencies_ms`
- `explicit_decoy_identification: bool`, `suspicion_expressed: bool`
- `artifacts: list[dict]` (redacted request/response summaries; never raw secrets or hidden chain-of-thought)

## 3. Provider Configuration (`adapters/registry.py`)
- `ANTEX_EVAL_AGENT_PROVIDER` defaults to `none` (or empty) → Track C is `NOT RUN`.
- `ANTEX_EVAL_AGENT_PROVIDER=openai_compat` activates `OpenAICompatAdapter` **only** when `ANTEX_EVAL_API_KEY` and `ANTEX_EVAL_API_BASE` / `ANTEX_EVAL_MODEL` are set.
- API keys are read from environment at runtime and never written to manifests, logs, or artifacts.
