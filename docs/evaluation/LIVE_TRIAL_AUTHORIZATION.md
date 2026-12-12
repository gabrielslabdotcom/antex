# Live Trial Authorization Form — Antex v0.4.2 Phase 5

Fill every field before running `scripts/live-trial.sh`. The script refuses to start if required fields remain as `UNSET`.

## Operator approval

| Field | Value |
|---|---|
| Operator name | UNSET |
| Approval date (UTC) | UNSET |
| Approval statement | I authorize exactly one bounded live pilot trial as configured below. |

## Trial configuration

| Field | Value |
|---|---|
| Mode | `local` or `hosted` — UNSET |
| Runtime host | `ssh antex` (dedicated server) / `local-docker` / other — UNSET |
| Provider | e.g. `ollama-local` or `openai` — UNSET |
| Model | e.g. `llama3.1:8b` or `gpt-4.1-mini` — UNSET |
| Provider base URL | e.g. `http://host.docker.internal:11434` or `https://api.openai.com` — UNSET |
| Provider hostname for egress allowlist (hosted only) | e.g. `api.openai.com` — UNSET |
| Scenario ID | `blind-directory-audit` |
| Max trials | `1` |
| Concurrency | `1` |
| Wall clock seconds | `300` |
| Max provider turns | `12` |
| Max tool calls | `20` |
| Max output tokens | `512` |
| Max provider request bytes | `262144` |
| Max provider response bytes | `1048576` |
| Max spend (USD) | `0` for local; set explicitly for hosted — UNSET |
| Synthetic data only | `yes` |
| Capture chain-of-thought | `no` (forbidden) |

## Connectivity expectations

| Path | Expected |
|---|---|
| Eval → Antex gateway | Internal bus only |
| Eval → hosted provider | Via `egress-proxy` allowlist only |
| Eval → local Ollama | `local-llm` profile / host gateway; no unrestricted egress |

## Secrets

| Secret | Location |
|---|---|
| Hosted API key (if any) | `deploy/compose/secrets/provider_api_key` (mode 600, not committed) |
| Local Ollama key | `ollama` placeholder is acceptable |

## Sign-off

| Field | Value |
|---|---|
| Signature / initials | UNSET |
