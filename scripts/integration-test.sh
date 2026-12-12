#!/usr/bin/env bash
# Phase 4 local integration suite.
# Default: in-process real gateway ASGI + deterministic fake provider (no credentials).
# Optional: DOCKER=1 to also exercise compose integration profile.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

export PYTHONPATH="$ROOT/services/eval-runner:$ROOT/libs:${PYTHONPATH:-}"

echo "[integration] Running fake-provider + gateway ASGI suite..."
python3 -m unittest tests.integration.test_e2e_gateway -v

if [[ "${DOCKER:-0}" == "1" ]]; then
  echo "[integration] Docker path requested..."
  if ! docker info >/dev/null 2>&1; then
    echo "[integration] BLOCKED: Docker daemon unavailable"
    exit 2
  fi
  ENV_FILE="$ROOT/deploy/compose/.env"
  if [[ ! -f "$ENV_FILE" ]]; then
    cp "$ROOT/deploy/compose/.env.example" "$ENV_FILE"
    chmod 600 "$ENV_FILE"
    python3 - "$ENV_FILE" <<'PY'
import secrets, sys
path = sys.argv[1]
text = open(path, encoding="utf-8").read()
ph = "replace-with-32-byte-random-hex"
while ph in text:
    text = text.replace(ph, secrets.token_hex(32), 1)
open(path, "w", encoding="utf-8").write(text)
PY
  fi
  export ANTEX_GIT_SHA="$(git rev-parse HEAD)"
  docker compose \
    -f deploy/compose/docker-compose.yml \
    -f deploy/compose/docker-compose.integration.yml \
    --profile eval \
    up -d --build
  echo "[integration] Compose stack started (eval profile). Inspect with docker compose ps."
fi

echo "[integration] Done."
