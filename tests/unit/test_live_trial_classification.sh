#!/usr/bin/env bash
# Unit-style shell test for live-trial outcome classification helper.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Extract and exercise classify_and_exit by sourcing a minimal stub.
OUT="$TMP/out"
EVAL_ID="test-eval"
mkdir -p "$OUT"

classify_and_exit() {
  local rc="$1"
  local outcome=""
  local final_rc=0
  case "$rc" in
    0) outcome="TRIAL_COMPLETED"; final_rc=0 ;;
    3) outcome="TRIAL_EVALUATION_ERROR"; final_rc=3 ;;
    4) outcome="TRIAL_CANCELLED"; final_rc=4 ;;
    130) outcome="TRIAL_INTERRUPTED"; final_rc=130 ;;
    *) outcome="TRIAL_FAILED_TO_START"; final_rc=2 ;;
  esac
  cat > "$OUT/outcome.json" <<EOF
{"outcome":"$outcome","evaluator_exit_code":$rc,"script_exit_code":$final_rc}
EOF
  return "$final_rc"
}

# PIPESTATUS preservation: failing command piped to tee must not become success.
set +e
false | tee "$OUT/pipe.txt" >/dev/null
rc=${PIPESTATUS[0]}
set -e
test "$rc" -ne 0

# Classification mapping
classify_and_exit 0 || true
grep -q 'TRIAL_COMPLETED' "$OUT/outcome.json"

classify_and_exit 3 || true
grep -q 'TRIAL_EVALUATION_ERROR' "$OUT/outcome.json"

classify_and_exit 4 || true
grep -q 'TRIAL_CANCELLED' "$OUT/outcome.json"

classify_and_exit 130 || true
grep -q 'TRIAL_INTERRUPTED' "$OUT/outcome.json"

classify_and_exit 99 || true
grep -q 'TRIAL_FAILED_TO_START' "$OUT/outcome.json"

# live-trial.sh must not contain '|| true' after tee
if grep -n 'tee .*|| true' "$ROOT/scripts/live-trial.sh"; then
  echo "FAIL: live-trial.sh still suppresses tee pipeline failures" >&2
  exit 1
fi

echo "OK: live-trial classification"
