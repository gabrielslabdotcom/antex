#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="python3"
if [ -f tests/requirements-dev.txt ]; then
  CI_VENV="${ANTEX_CI_VENV:-/tmp/antex-ci-venv}"
  if [ ! -x "$CI_VENV/bin/python" ]; then
    python3 -m venv "$CI_VENV"
  fi
  "$CI_VENV/bin/python" -m pip install -q -r tests/requirements-dev.txt
  PYTHON_BIN="$CI_VENV/bin/python"
fi

echo "[ci] 1. Running schema validation tests..."
"$PYTHON_BIN" -m unittest discover -s tests/schema -v

echo "[ci] 2. Running unit tests..."
"$PYTHON_BIN" -m unittest discover -s tests/unit -v

echo "[ci] 3. Running security/hardening static tests..."
"$PYTHON_BIN" -m unittest discover -s tests/security -v

echo "[ci] 4. Running secret pattern scan..."
if rg -n --hidden --glob '!.git' --glob '!agent_deception_appliance_workbook' \
  '(AKIA[0-9A-Z]{16}|-----BEGIN (RSA|EC|OPENSSH) PRIVATE KEY-----|ghp_[A-Za-z0-9]{36})' .; then
  echo "[ci] FAIL: Potential secret detected!"
  exit 1
else
  echo "[ci] Secret pattern scan clean."
fi

echo "[ci] 5. Checking docker compose config (if docker available)..."
if command -v docker >/dev/null 2>&1; then
  ANTEX_ADMIN_TOKEN=ci-dummy ANTEX_CONFIG_SIGNING_KEY=ci-dummy ANTEX_INTERNAL_TOKEN=ci-dummy \
    docker compose -f deploy/compose/docker-compose.yml config -q
  echo "[ci] docker compose config OK."
else
  echo "[ci] docker not installed locally; skipping compose config check."
fi

echo "[ci] All local CI checks passed."
