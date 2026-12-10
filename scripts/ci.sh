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

echo "[ci] 4. Running secret pattern scan (fail-closed Python scanner)..."
"$PYTHON_BIN" scripts/secret_scan.py .

echo "[ci] 5. Checking docker compose config (if docker available)..."
if command -v docker >/dev/null 2>&1; then
  ANTEX_ADMIN_TOKEN=ci-dummy ANTEX_CONFIG_SIGNING_KEY=ci-dummy ANTEX_INTERNAL_TOKEN=ci-dummy \
    docker compose -f deploy/compose/docker-compose.yml config -q
  echo "[ci] docker compose config OK."
else
  echo "[ci] docker not installed locally; skipping compose config check."
fi

echo "[ci] All local CI checks passed."
