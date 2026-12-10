# Antex — Security Hardening & Cleanup (Lab / Pre-Production)

If a **deception-plane agent** or malware reaches the **host OS**, these are the main exposure points and what to do about them.

## Critical findings (lab defaults)

| Risk | Why it matters | Cleanup |
|------|----------------|---------|
| **`deploy/compose/.env` mode 644** | Any local UNIX user can read admin/internal/signing tokens | Run [`deploy/hardening/lock-down-secrets.sh`](../deploy/hardening/lock-down-secrets.sh) → **chmod 600** on `.env` only (avoid `--mirror` unless you need split files for rotation) |
| **`NOPASSWD:ALL` for deploy user** | Full root without a password for autonomous deploy | After build, **remove** or replace with scoped rules (see below) |
| **User in `docker` group** | `docker inspect` reveals **all** container env vars (tokens) | Use a dedicated deploy user; don’t run untrusted agents as that user |
| **Admin token in browser `localStorage`** | XSS or local profile access exposes mgmt token | Prefer short-lived tokens; use header per session; clear after testing |
| **Tokens only rotated at create** | Stolen `.env` stays valid until rotated | Rotate after any suspicion (procedure below) |
| **Mgmt on `0.0.0.0:9443`** | LAN-wide management if firewall slips | Restrict UFW to your **operator CIDR** (`MGMT_ALLOW_CIDR`); bind `ANTEX_MGMT_BIND_IP` if needed |
| **Shell history (`HISTSIZE=1000`)** | Past `sed`, `openssl`, token exports recoverable from `~/.bash_history` | Run [`secure-shell-history.sh`](../deploy/hardening/secure-shell-history.sh) → **HISTSIZE=0**, wipe existing files |

`.env` is in [`.gitignore`](../.gitignore) — **never commit** it. Repo copies should only have [`.env.example`](../deploy/compose/.env.example).

## Run cleanup on the appliance

```bash
ssh defender-appliance 'cd ~/antex && bash deploy/hardening/lock-down-secrets.sh'
ssh defender-appliance 'bash ~/antex/deploy/hardening/secure-shell-history.sh'
```

## Rotate secrets (invalidates old tokens)

On the appliance host:

```bash
cd ~/antex/deploy/compose
cp .env .env.bak.$(date +%Y%m%d)   # encrypted backup off-box, then delete from VM when done
NEW_ADMIN=$(openssl rand -hex 32)
NEW_SIGN=$(openssl rand -hex 32)
NEW_INT=$(openssl rand -hex 32)
# Edit .env replacing the three token lines, or:
sed -i "s/^ANTEX_ADMIN_TOKEN=.*/ANTEX_ADMIN_TOKEN=$NEW_ADMIN/" .env
sed -i "s/^ANTEX_CONFIG_SIGNING_KEY=.*/ANTEX_CONFIG_SIGNING_KEY=$NEW_SIGN/" .env
sed -i "s/^ANTEX_INTERNAL_TOKEN=.*/ANTEX_INTERNAL_TOKEN=$NEW_INT/" .env
chmod 600 .env
cd ~/antex && bash scripts/deploy-antex.sh
```

Sign in again in the Admin UI using the new **admin** token (sessions are server-side and invalidated on restart). **Do not paste tokens into chat logs.**

## Tighten sudo (after autonomous build is done)

Scoped rules are shipped as [`deploy/hardening/antex-agent.sudoers`](../deploy/hardening/antex-agent.sudoers). Install on the appliance:

```bash
bash ~/antex/deploy/hardening/install-scoped-sudo.sh
```

This replaces `NOPASSWD:ALL` with apt, docker, systemctl, ufw, usermod, tee, truncate, and iptables only.

**One-shot baseline** (secrets + history): `bash deploy/hardening/apply-security-baseline.sh`

**Mac (developer):** `~/.zshrc` uses `HIST_IGNORE_SPACE` — prefix secret commands with a leading space so they are not stored.

## Agent-on-OS threat model (short)

- **Deception port 9080** must not expose `.env`, SSH keys, or Docker socket (containers don’t mount docker.sock — good).
- If the **same OS user** runs agents and `docker compose`, assume **game over** for appliance secrets — use a **separate** lab user/VM for “untrusted agent runs host code” tests.
- **Telemetry/event volumes** may hold session metadata; not production secrets, but wipe volumes for a clean retest:  
  `docker compose down -v` (destructive).

## Synthetic vs real data

Shipped scenarios use `example.invalid`, `antex_syn_*` tokens only ([synthetic policy](DATA_CLASSIFICATION_AND_SYNTHETIC_POLICY.md)). No real credentials belong in `config/` or `environments/`.

## Mac / developer machine

- No `deploy/compose/.env` should exist in the repo workspace on disk if you sync to git remotes; only on the VM.
- Clear shell history if you exported tokens: `history -d <n>` or rotate tokens instead.