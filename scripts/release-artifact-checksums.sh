#!/usr/bin/env bash
# Generate SHA-256 checksums for Antex release artifacts (config, schemas, compose).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

OUT_DIR="$ROOT_DIR/dist/checksums"
OUT_FILE="$OUT_DIR/SHA256SUMS"
mkdir -p "$OUT_DIR"

HASH_CMD="sha256sum"
if ! command -v sha256sum >/dev/null 2>&1; then
  HASH_CMD="shasum -a 256"
fi

find config schemas deploy/compose/docker-compose.yml -type f | LC_ALL=C sort | xargs $HASH_CMD > "$OUT_FILE"
echo "[checksums] Wrote $OUT_FILE ($(wc -l < "$OUT_FILE" | tr -d ' ') files)"
