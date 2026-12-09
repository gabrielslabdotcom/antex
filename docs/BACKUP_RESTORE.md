# Antex — Backup and Restore

## What to Back Up
1. **Configuration & Schemas:** `config/`, `schemas/`, and signed config exports (`GET /v1/config/export`).
2. **Secrets (encrypted offline vault only):** `deploy/compose/.env` (never store in git).
3. **Runtime/Evidence Volumes (Phase 2+):** Docker volumes (`antex_runtime`, and future event/evidence volumes).

## Backup Procedure
```bash
mkdir -p backups/$(date +%Y%m%d)
tar -czf backups/$(date +%Y%m%d)/antex-config.tar.gz config/ schemas/ deploy/compose/docker-compose.yml
```

## Restore Procedure
1. Provision a clean Ubuntu Server LTS host and run `deploy/hardening/bootstrap-antex.sh`.
2. Restore `config/`, `schemas/`, `deploy/compose/docker-compose.yml`, and `deploy/compose/.env` from encrypted backup.
3. Start the stack:
   ```bash
   docker compose -f deploy/compose/docker-compose.yml up -d --build
   ```
4. Verify `GET /healthz`, `GET /readyz`, and `GET /v1/config/validate`.
