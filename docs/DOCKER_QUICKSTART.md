# Antex Docker Quickstart

Run Antex in any environment with Docker (macOS, Windows with Docker Desktop / WSL2, or Linux) in under 5 minutes. No host firewall changes or root directory setup required.

> **Authorized use only:** Deploy Antex only in networks and lab environments you own or are explicitly authorized to monitor. See [`docs/PRODUCT_CHARTER.md`](PRODUCT_CHARTER.md).

---

## Prerequisites

- **Docker Desktop** (macOS / Windows) or **Docker Engine + Docker Compose v2** (Linux)
- **Python 3** (used only by the quickstart script to generate random tokens if needed)
- **4 GB RAM** minimum available to Docker
- Ports **9080** (deception gateway) and **9443** (management API & Admin UI) free on localhost

---

## Step 1: Clone the repository

```bash
git clone https://github.com/gabrielslabdotcom/antex.git
cd antex
```

*(Replace the URL with your fork if applicable.)*

---

## Step 2: Run the quickstart script

```bash
./scripts/quickstart-docker.sh
```

What this does:
1. Creates `deploy/compose/.env` from `.env.example` (if it doesn't already exist).
2. Generates cryptographically random 32-byte tokens for `ANTEX_ADMIN_TOKEN`, `ANTEX_CONFIG_SIGNING_KEY`, and `ANTEX_INTERNAL_TOKEN`.
3. Builds and starts the 6 core services using `docker-compose.yml` plus the portable `docker-compose.quickstart.yml` overlay (which stores access logs in a Docker volume instead of requiring `/var/log/antex` on the host).

---

## Step 3: Verify everything is healthy

Give the containers ~10–15 seconds to pass health checks, then run:

```bash
curl -fsS http://localhost:9443/healthz
curl -fsS http://localhost:9080/healthz
```

You can also check container status:

```bash
docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.quickstart.yml ps
```

---

## Step 4: Open the Admin UI (optional)

1. Open **http://localhost:9443/ui** in your browser.
2. Sign in using the built-in Admin UI sign-in form with your `ANTEX_ADMIN_TOKEN` (printed at the end of Step 2, or found in `deploy/compose/.env`). The UI exchanges the token via `POST /v1/auth/session` for an `HttpOnly` server-side session cookie and an in-memory CSRF token (no `localStorage` is used).
3. View the live overview and active synthetic scenario, and use **Sign out** when finished. Note: management sessions are stored in memory and are invalidated when `control-api` restarts.

---

## Step 5: Stop and clean up

Stop containers (keeps data volumes):

```bash
docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.quickstart.yml down
```

Stop containers **and** delete all local volumes (events, audit logs, scenarios):

```bash
docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.quickstart.yml down -v
```

---

## Troubleshooting

| Symptom | Cause & Fix |
|---|---|
| `ANTEX_ADMIN_TOKEN must be set` | Run `./scripts/quickstart-docker.sh` or copy `deploy/compose/.env.example` to `deploy/compose/.env` and replace the placeholder tokens. |
| `port is already allocated` (9080 or 9443) | Another service is using 9080 or 9443. Stop that service or edit the host port mapping in `deploy/compose/docker-compose.yml`. |
| `Connection refused` right after startup | Services are still initializing. Wait 10–15 seconds and re-run `curl` or check `docker compose ... ps`. |
| `400 Invalid Host header` when accessing remotely | Add your server's IP or hostname to `ANTEX_TRUSTED_HOSTS` in `deploy/compose/.env` (e.g., `ANTEX_TRUSTED_HOSTS=localhost,127.0.0.1,192.0.2.10`) and restart `control-api`. |
| Slow first build on Apple Silicon | First build pulls Python base images and installs dependencies; subsequent starts are cached and fast. |

---

## Production / Hardened Appliance Deploy

For a hardened single-node Ubuntu Server LTS deployment with UFW firewall rules, egress deny, and host JSONL logging for SIEM ingestion, see [`docs/INSTALL_ANTEX.md`](INSTALL_ANTEX.md) and [`docs/OPERATOR_MANUAL.md`](OPERATOR_MANUAL.md).
