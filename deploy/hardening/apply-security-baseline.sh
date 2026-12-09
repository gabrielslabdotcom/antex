#!/usr/bin/env bash
# Run on the Antex appliance after deploy: secrets permissions + shell history.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
bash "$ROOT/deploy/hardening/lock-down-secrets.sh"
bash "$ROOT/deploy/hardening/secure-shell-history.sh"
echo "[baseline] Security baseline applied."