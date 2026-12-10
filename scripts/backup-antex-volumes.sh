#!/usr/bin/env bash
# Backup Antex configuration, schemas, and compose files to a timestamped archive.
# Set DRY_RUN=1 to preview without writing.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_DIR="${ANTEX_BACKUP_DIR:-$ROOT_DIR/backups/$STAMP}"
ARCHIVE="$OUT_DIR/antex-config-$STAMP.tar.gz"

if [ "${DRY_RUN:-0}" = "1" ]; then
  echo "[backup] DRY_RUN=1: would archive config/, schemas/, deploy/compose/docker-compose.yml -> $ARCHIVE"
  exit 0
fi

mkdir -p "$OUT_DIR"
tar -czf "$ARCHIVE" config/ schemas/ deploy/compose/docker-compose.yml
chmod 600 "$ARCHIVE"
echo "[backup] Wrote $ARCHIVE"
