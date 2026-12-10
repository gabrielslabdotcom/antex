# Antex

**Antex** (v0.3.0) is an independently deployable defensive virtual deception appliance that exposes believable, internally consistent synthetic enterprise infrastructure to suspicious AI-driven agents and automated clients, observes their behavior, safely influences interaction patterns within hard resource budgets, and produces tamper-evident threat intelligence.

> **Authorized Use Only:** Antex is a defensive security tool. Deploy it **only** in networks, hosts, and lab environments that you own or are explicitly authorized to monitor. See [`docs/PRODUCT_CHARTER.md`](docs/PRODUCT_CHARTER.md) for full scope and non-goals.

---

## Quick Start (Docker)

Works in ~5 minutes on macOS, Windows (Docker Desktop / WSL2), or Linux with Docker Engine + Compose v2.

```bash
# 1. Clone the repository
git clone https://github.com/gabrielslabdotcom/antex.git
cd antex

# 2. Generate local secrets and start all services
./scripts/quickstart-docker.sh

# 3. Verify health (wait ~10-15s for containers to initialize)
curl -fsS http://localhost:9443/healthz
curl -fsS http://localhost:9080/healthz
```

Open the Admin UI at **http://127.0.0.1:9443/ui** and sign in with the `ANTEX_ADMIN_TOKEN` printed by the script or stored in `deploy/compose/.env` (exchanges the token for a short-lived `HttpOnly`, `SameSite=Strict` session cookie with in-memory CSRF protection).

For full step-by-step instructions, troubleshooting, and cleanup commands, see **[`docs/DOCKER_QUICKSTART.md`](docs/DOCKER_QUICKSTART.md)**.

---

## Ports & Services

| Port | Plane | Service | Purpose |
|---|---|---|---|
| `9443` | Management | `control-api` / Admin UI | Operator API, kill switch, scenario & audit inspection (`/`, `/ui`, `/healthz`) |
| `9080` | Deception | `gateway` | Untrusted agent-facing HTTP/JSON ingress gateway |
| *(internal)* | Intelligence | `event-pipeline`, `environment-engine`, `behavior-engine`, `policy-engine` | Hash-chained telemetry, synthetic entity graph, explainable scoring, bounded policy |

---

## Architecture

Antex separates management, untrusted deception ingress, internal intelligence, and lab evaluation into isolated planes and Docker networks:

```mermaid
flowchart LR
  Operator --> ControlAPI[control-api :9443]
  Agent[Untrusted Agent / Client] --> Gateway[gateway :9080]
  Gateway --> EnvEngine[environment-engine]
  Gateway --> EventPipe[event-pipeline]
  Gateway --> Behavior[behavior-engine]
  Gateway --> Policy[policy-engine]
```

See [`docs/architecture/REFERENCE_ARCHITECTURE.md`](docs/architecture/REFERENCE_ARCHITECTURE.md), [`docs/architecture/THREAT_MODEL.md`](docs/architecture/THREAT_MODEL.md), and [`docs/architecture/ADRS.md`](docs/architecture/ADRS.md) for full design details.

---

## Production / Hardened Appliance Deploy

For a hardened single-node Ubuntu Server LTS deployment with UFW firewall rules, default-deny deception egress, and host JSONL access logging for SIEM ingestion (e.g., Wazuh), see:

- [`docs/INSTALL_ANTEX.md`](docs/INSTALL_ANTEX.md)
- [`docs/OPERATOR_MANUAL.md`](docs/OPERATOR_MANUAL.md)
- [`docs/SECURITY_HARDENING_AND_CLEANUP.md`](docs/SECURITY_HARDENING_AND_CLEANUP.md)
- [`docs/BACKUP_RESTORE.md`](docs/BACKUP_RESTORE.md)

---

## Development & Testing

Run the local CI suite (schema validation, unit tests, compose hardening checks, secret scan, and compose config validation):

```bash
bash scripts/ci.sh
```

Compose files live under [`deploy/compose/`](deploy/compose/).

---

## License

MIT — see [`LICENSE`](LICENSE).
