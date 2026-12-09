#!/usr/bin/env bash
# Phase 8 first-boot helper — network planes and secrets (run on appliance host).
set -euo pipefail
REPO_DIR="${REPO_DIR:-$HOME/antex}"
cd "$REPO_DIR"
bash deploy/hardening/bootstrap-antex.sh
if [ ! -f deploy/compose/.env ]; then
  cp deploy/compose/.env.example deploy/compose/.env
  for _ in 1 2 3; do
    sed -i "0,/replace-with-32-byte-random-hex/s//$(openssl rand -hex 32)/" deploy/compose/.env
  done
fi
bash scripts/deploy-antex.sh
echo "[first-boot] Antex $(cat deploy/packaging/VERSION) is running."