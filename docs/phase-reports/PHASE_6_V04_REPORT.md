# Antex v0.4 — Phase 6 Report (Management, Deployment, and Release Hardening)

**Status:** COMPLETE — Ready for operator acceptance (do not publish or claim production readiness without explicit approval)  
**Baseline commit:** `2efb8d6c42a1fd6c759caa6b2c5aa5897130c9f6`

---

## 1. Scope Implemented

1. **Loopback-first bind defaults (explicit opt-in for external exposure):**
   - Changed `ANTEX_MGMT_BIND_IP` and `ANTEX_DECEPTION_BIND_IP` defaults from `0.0.0.0` to `127.0.0.1` in `deploy/compose/docker-compose.yml` and `deploy/compose/.env.example`.
   - Verified `gateway` is not attached to the `mgmt` network via `tests/security/test_compose_hardening.py`.

2. **Server-side management sessions + CSRF + CIDR allowlist:**
   - Added `libs/antex_core/admin_session.py` (`AdminSessionStore`, `hash_client_ip`, `parse_allow_cidrs`, `is_ip_allowed`).
   - Added `POST /v1/auth/session` (exchanges admin token for `HttpOnly; Secure; SameSite=Strict` cookie + in-memory `csrf_token`) and `POST /v1/auth/logout` in `apps/control-api/main.py`.
   - Updated all `/v1/*` management endpoints to accept either `X-Antex-Admin-Token` (automation) or a valid session cookie (+ `X-Antex-Csrf-Token` on mutating requests).
   - Added `ANTEX_MGMT_ALLOW_CIDRS` middleware (default `127.0.0.1/32,::1/128`) rejecting unauthorized source IPs with `403`.

3. **Admin UI (`apps/admin-ui/static/index.html`):**
   - Removed all `localStorage` usage (`antexAdminToken`).
   - Implemented sign-in form, in-memory CSRF token, and sign-out button.
   - Enforced via `tests/security/test_admin_ui_contract.py`.

4. **Backup, checksums, and operator documentation:**
   - Added `scripts/backup-antex-volumes.sh` (tested with `DRY_RUN=1`) and `scripts/release-artifact-checksums.sh` (generated `dist/checksums/SHA256SUMS` for 14 files).
   - Updated `README.md`, `scripts/quickstart-docker.sh`, and `docs/RELEASE_NOTES.md` (separating tested capabilities from planned/unexecuted items).

---

## 2. Files Added / Modified

- **Added:**
  - `libs/antex_core/admin_session.py`
  - `scripts/backup-antex-volumes.sh`
  - `scripts/release-artifact-checksums.sh`
  - `tests/unit/test_admin_session.py`
  - `tests/security/test_admin_ui_contract.py`
  - `tests/security/test_egress_deny_script.py`
  - `docs/phase-reports/PHASE_6_V04_REPORT.md`
- **Modified:**
  - `deploy/compose/docker-compose.yml`
  - `deploy/compose/.env.example`
  - `apps/control-api/main.py`
  - `apps/admin-ui/static/index.html`
  - `scripts/quickstart-docker.sh`
  - `README.md`
  - `docs/RELEASE_NOTES.md`
  - `tests/security/test_compose_hardening.py`

---

## 3. Verification (`bash scripts/ci.sh`)

- **Schema tests:** 5/5 PASS
- **Unit tests:** 48/48 PASS (0 skipped)
- **Security/hardening tests:** 15/15 PASS
- **Backup dry-run:** PASS (`DRY_RUN=1 bash scripts/backup-antex-volumes.sh`)
- **Release checksums:** PASS (`dist/checksums/SHA256SUMS`, 14 files)
- **Secret pattern scan:** Clean
- **Docker compose config:** OK

---

## 4. Operator Manual Checklist (NOT RUN in Local CI)

The following require a privileged single-node lab host or authorized external credentials and are honestly marked **NOT RUN** in CI:

- **Runtime `iptables` egress-deny apply & DNS egress test:** `NOT RUN` (requires root + running Docker daemon on target Linux VM: `sudo bash deploy/hardening/antex-egress-deny.sh`).
- **Live backup/restore, upgrade/rollback, and host reboot drill:** `NOT RUN` (procedure documented in `docs/BACKUP_RESTORE.md`).
- **Autonomous AI-agent evaluation pilot (Track C):** `NOT RUN` (requires operator-configured provider credentials).
- **OVA / OVF / Proxmox appliance packaging:** `NOT APPLICABLE` (not built in this repository).
