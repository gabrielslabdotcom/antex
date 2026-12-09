# Antex Operator Manual (v0.3.0)

## Deployment
1. Ubuntu Server LTS host with SSH access.
2. Run [`deploy/packaging/first-boot.sh`](../deploy/packaging/first-boot.sh) or follow [`INSTALL_ANTEX.md`](INSTALL_ANTEX.md).

## Network planes
- **Management:** TCP 9443 (control API + admin UI at `/` and `/ui`).
- **Deception:** TCP 9080 (agent-facing gateway).
- **Internal buses:** Docker networks only (`internal_bus`, `deception_internal`).

## Operations
| Task | Command / endpoint |
|---|---|
| Health | `curl http://HOST:9443/healthz`, `curl http://HOST:9080/healthz` |
| Kill switch | `POST /v1/kill-switch?active=true` with `X-Antex-Admin-Token` |
| Config validate | `GET /v1/config/validate` |
| Scenario CLI | `python3 scripts/scenario_cli.py preview --seed 42` |
| Eval lab (opt-in) | `docker compose --profile eval run --rm eval-runner` |
| Isolation test | `bash scripts/isolation-test.sh` |

## Backup
See [`BACKUP_RESTORE.md`](BACKUP_RESTORE.md).

## Sizing (recommended lab)
- CPU: 4 vCPU
- RAM: 8 GB
- Disk: 40 GB

## SIEM (Wazuh)

- Management access JSONL: `/var/log/antex/control-api-access.jsonl` (agent group `antex`, rules `100801`–`100807`).
- Evidence: [docs/evidence/wazuh-pentest-20261209.md](evidence/wazuh-pentest-20261209.md).
