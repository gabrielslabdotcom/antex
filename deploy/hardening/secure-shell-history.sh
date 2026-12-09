#!/usr/bin/env bash
# Disable persistent shell history on the Antex appliance (reduces secret leakage via sed/openssl in CLI).
set -euo pipefail

MARKER_BEGIN="# BEGIN ANTEX_DISABLE_HISTORY"
MARKER_END="# END ANTEX_DISABLE_HISTORY"
PROFILE_SNIPPET="/etc/profile.d/antex-disable-history.sh"

install_profile_snippet() {
  sudo /usr/bin/tee "$PROFILE_SNIPPET" >/dev/null <<'EOF'
# Antex: do not write interactive shell history on the appliance host.
export HISTSIZE=0
export HISTFILESIZE=0
export HISTFILE=/dev/null
EOF
  sudo chmod 644 "$PROFILE_SNIPPET"
  echo "[history] Installed $PROFILE_SNIPPET (HISTSIZE=0, HISTFILE=/dev/null)."
}

patch_bashrc() {
  local rc="${HOME}/.bashrc"
  [[ -f "$rc" ]] || touch "$rc"
  if grep -q "$MARKER_BEGIN" "$rc" 2>/dev/null; then
    echo "[history] ${rc} already patched."
    return
  fi
  cat >>"$rc" <<EOF

$MARKER_BEGIN
export HISTSIZE=0
export HISTFILESIZE=0
export HISTFILE=/dev/null
set +o history 2>/dev/null || true
$MARKER_END
EOF
  echo "[history] Appended disable block to ${rc}."
}

wipe_history_files() {
  : >"${HOME}/.bash_history" 2>/dev/null || true
  history -c 2>/dev/null || true
  rm -f "${HOME}/.lesshst" "${HOME}/.python_history" 2>/dev/null || true
  echo "[history] Cleared ${HOME} history files."
}

wipe_root_history() {
  if sudo test -f /root/.bash_history 2>/dev/null; then
    sudo /usr/bin/truncate -s 0 /root/.bash_history
    echo "[history] Cleared /root/.bash_history."
  fi
}

install_profile_snippet
patch_bashrc
wipe_history_files
wipe_root_history
echo "[history] Done. Open a new shell or 'source ~/.bashrc' for settings to apply."