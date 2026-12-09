# Antex — Phase 1 Report (Secure Appliance Foundation)

**Date:** 2026-12-09  
**Status:** Complete — self-gate **PASS** (autonomous mode)

## Deliverables

| Item | Location |
|---|---|
| Repo scaffold (`apps/`, `deploy/`, `scripts/`, `tests/`, CI) | Repository root |
| Control API (health, config validate/export, kill switch) | [`apps/control-api/`](../apps/control-api/) |
| Gateway stub (health/ready, kill-switch aware) | [`apps/gateway/`](../apps/gateway/) |
| Hardened Compose stack | [`deploy/compose/docker-compose.yml`](../deploy/compose/docker-compose.yml) |
| Host bootstrap + egress deny | [`deploy/hardening/bootstrap-antex.sh`](../deploy/hardening/bootstrap-antex.sh), [`antex-egress-deny.sh`](../deploy/hardening/antex-egress-deny.sh) |
| Install / backup docs | [`docs/INSTALL_ANTEX.md`](../INSTALL_ANTEX.md), [`docs/BACKUP_RESTORE.md`](../BACKUP_RESTORE.md) |
| SBOM inventory (pip freeze) | [`dist/sbom/`](../dist/sbom/) |

## Host Baseline (appliance VM)

- User: dedicated deploy user with `sudo -n` OK, member of `docker`
- Docker: 29.1.3, Compose 2.40.3
- Stack published: **9443** (control-api), **9080** (gateway)

## Tests Executed

### Local CI (`bash scripts/ci.sh`)
```
Ran 5 schema tests — OK
Ran 6 compose hardening tests — OK
Secret pattern scan clean
docker compose config OK
```

### Runtime isolation (`ssh defender-appliance 'cd ~/antex && bash scripts/isolation-test.sh'`)
```
AC-09 egress deny — PASS
AC-08 mgmt unreachable from gateway — PASS
Non-root users 10001:10001 — PASS
No docker.sock — PASS
Host health 9443/9080 — PASS
```

## Design Notes (autonomous decisions)

1. **`deception` network not `internal`:** Docker does not publish host ports for services on internal-only networks; gateway uses `deception` (published) + `deception_internal` (`internal: true`) for future workloads.
2. **Egress deny:** [`antex-egress-deny.sh`](../deploy/hardening/antex-egress-deny.sh) inserts `DOCKER-USER` iptables rules for deception containers (AC-09).
3. **SBOM:** `docker sbom` unavailable on host; captured **pip freeze** inventories in `dist/sbom/` as Phase 1 dependency manifest (Syft planned in CI when tooling available).

## Phase 1 Gate Checklist

| Check | Status |
|---|---|
| Reproducible install documented | PASS |
| Non-root containers | PASS |
| Cap drop / no-new-privileges / read-only rootfs | PASS |
| No Docker socket mounts | PASS |
| Mgmt/deception separation (AC-08) | PASS |
| Deception egress deny (AC-09) | PASS |
| Health/readiness endpoints | PASS |
| Secret scan (CI) | PASS |
| SBOM artifact | PASS (pip freeze interim) |
| No agent deception behavior yet | PASS |

**Proceed to Phase 2** without human gate per autonomous build policy.