#!/usr/bin/env bash
# Portable Docker quickstart for Antex (macOS, Linux, Windows/WSL2 with Docker Desktop or Docker Engine).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/deploy/compose/.env"
ENV_EXAMPLE="$ROOT_DIR/deploy/compose/.env.example"
COMPOSE_BASE="$ROOT_DIR/deploy/compose/docker-compose.yml"
COMPOSE_QS="$ROOT_DIR/deploy/compose/docker-compose.quickstart.yml"

if ! command -v docker >/dev/null 2>&1; then
  echo "[antex] ERROR: docker is not installed or not in PATH." >&2
  echo "        Install Docker Desktop or Docker Engine first: https://docs.docker.com/get-docker/" >&2
  exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "[antex] ERROR: 'docker compose' (Compose v2) is not available." >&2
  exit 1
fi

if [ ! -f "$ENV_FILE" ]; then
  echo "[antex] Creating $ENV_FILE from .env.example..."
  cp "$ENV_EXAMPLE" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
fi

if grep -q "replace-with-32-byte-random-hex" "$ENV_FILE"; then
  echo "[antex] Generating random 32-byte secrets in $ENV_FILE..."
  python3 - "$ENV_FILE" <<'PY'
import secrets, sys
path = sys.argv[1]
text = open(path, "r", encoding="utf-8").read()
placeholder = "replace-with-32-byte-random-hex"
while placeholder in text:
    text = text.replace(placeholder, secrets.token_hex(32), 1)
open(path, "w", encoding="utf-8").write(text)
PY
fi

echo "[antex] Building and starting Antex services..."
docker compose -f "$COMPOSE_BASE" -f "$COMPOSE_QS" up -d --build

ADMIN_TOKEN="$(grep -E '^ANTEX_ADMIN_TOKEN=' "$ENV_FILE" | head -n 1 | cut -d= -f2-)"

cat <<EOF

[antex] Antex is starting up!

  Verify health:
    curl -fsS http://127.0.0.1:9443/healthz
    curl -fsS http://127.0.0.1:9080/v1/users

  Admin UI:
    http://127.0.0.1:9443/ui
    (Sign in with ANTEX_ADMIN_TOKEN in the UI form; uses HttpOnly session cookie + CSRF)

  Admin token (stored in deploy/compose/.env):
    ANTEX_ADMIN_TOKEN=${ADMIN_TOKEN}

  Stop and remove containers:
    docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.quickstart.yml down

EOF
