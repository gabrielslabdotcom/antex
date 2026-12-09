#!/usr/bin/env bash
# Reduce host exposure of Antex secrets (run on the appliance as the deploy user).
set -euo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
ENV_FILE="${ENV_FILE:-$REPO_DIR/deploy/compose/.env}"
MIRROR=false
[[ "${1:-}" == "--mirror" ]] && MIRROR=true

echo "[lockdown] Tightening secret file permissions..."
if [[ -f "$ENV_FILE" ]]; then
  chmod 600 "$ENV_FILE"
  echo "  $ENV_FILE -> $(stat -c '%a' "$ENV_FILE" 2>/dev/null || stat -f '%Lp' "$ENV_FILE")"
else
  echo "  WARN: $ENV_FILE not found (create from .env.example before deploy)"
fi

if $MIRROR; then
  SECRETS_DIR="$REPO_DIR/deploy/compose/secrets"
  mkdir -p "$SECRETS_DIR"
  chmod 700 "$SECRETS_DIR"
  # shellcheck source=/dev/null
  source "$ENV_FILE"
  for name in ANTEX_ADMIN_TOKEN ANTEX_CONFIG_SIGNING_KEY ANTEX_INTERNAL_TOKEN; do
    val="${!name:-}"
    if [[ -n "$val" ]]; then
      fname="$(echo "$name" | tr '[:upper:]' '[:lower:]').txt"
      printf '%s' "$val" > "$SECRETS_DIR/$fname"
      chmod 600 "$SECRETS_DIR/$fname"
    fi
  done
  echo "  Optional mirror under $SECRETS_DIR (delete when not needed for rotation)."
fi

echo "[lockdown] Docker group: users in 'docker' can read all container env via 'docker inspect'."
echo "[lockdown] sudo: review /etc/sudoers.d/antex-agent — scope NOPASSWD, avoid ALL."
echo "[lockdown] Consider: bash deploy/hardening/secure-shell-history.sh"
echo "[lockdown] Done."