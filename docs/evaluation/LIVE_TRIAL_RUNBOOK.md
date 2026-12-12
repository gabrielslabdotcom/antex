# Live Trial Runbook — Antex v0.4.2 Phase 5

Operator runs the live trial. The agent prepares tooling and analyzes artifacts afterward.

## Preferred runtime

Use the dedicated Antex lab server:

```bash
ssh antex
cd ~/antex
```

Sync latest tree from the workstation first if needed:

```bash
rsync -az --exclude '.venv*' --exclude '.git' --exclude 'antex_v0*' --exclude 'dist' \
  ./ antex:~/antex/
```

## Preconditions

1. Phases 0–4 reports exist and recommend approval.
2. Complete [LIVE_TRIAL_AUTHORIZATION.md](LIVE_TRIAL_AUTHORIZATION.md) (no `UNSET` required fields).
3. For hosted mode: place API key in `deploy/compose/secrets/provider_api_key` (`chmod 600`).
4. For local mode on the dedicated server: ensure Ollama (or another allowlisted local endpoint) is reachable as configured.

## Run

From the Antex repo root (on workstation or `ssh antex`):

```bash
# Local / Ollama-style pilot
./scripts/live-trial.sh --mode local

# Hosted provider via egress-proxy
./scripts/live-trial.sh --mode hosted
```

On the dedicated server after sync:

```bash
ssh antex 'cd ~/antex && ./scripts/live-trial.sh --mode local'
```

## Outputs

Artifacts land in:

```
dist/live-trials/<evaluation_id>/
  authorization.md          # copy of the filled form
  preflight.json
  results.json              # provenance evaluation report
  egress-audit.jsonl        # if egress-proxy used (hosted)
  docker-ps.txt
  NOTES.md
```

This directory is gitignored. Do not commit secrets.

## After the trial

Send the agent the path to `dist/live-trials/<evaluation_id>/` (or the remote path on `antex`). The agent will fill `docs/phase-reports/PHASE_5_LIVE_TRIAL_REPORT.md` from evidence only.
