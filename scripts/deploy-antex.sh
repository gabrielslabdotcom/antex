#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT_DIR/deploy/compose/docker-compose.yml}"

cd "$ROOT_DIR/deploy/compose"
docker compose up -d --build
bash "$ROOT_DIR/deploy/hardening/antex-egress-deny.sh"
bash "$ROOT_DIR/scripts/isolation-test.sh"