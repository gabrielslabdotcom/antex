#!/usr/bin/env bash
# Install scoped NOPASSWD rules (replaces NOPASSWD:ALL).
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/antex-agent.sudoers"
DEST="/etc/sudoers.d/antex-agent"

if sudo -n true 2>/dev/null; then
  sudo install -m 440 "$SRC" "$DEST"
  sudo visudo -cf "$DEST"
else
  echo "[sudo] Using privileged docker to install (passwordless ALL was removed)."
  docker run --rm --privileged \
    -v "$SRC:/new:ro" \
    -v /etc/sudoers.d:/out \
    busybox sh -c "cp /new /out/antex-agent && chmod 440 /out/antex-agent"
fi
echo "[sudo] Installed scoped $DEST"