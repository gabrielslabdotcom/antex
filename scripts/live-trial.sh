#!/usr/bin/env bash
# Phase 5 controlled live trial — operator-run only.
# Modes: --mode local | --mode hosted
#
# Exit codes:
#   0   TRIAL_COMPLETED
#   2   TRIAL_FAILED_TO_START (preflight / config / docker)
#   3   TRIAL_EVALUATION_ERROR
#   4   TRIAL_CANCELLED
#   130 TRIAL_INTERRUPTED
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODE=""
OUT=""
EVAL_ID=""
INTERRUPTED=0

classify_and_exit() {
  local rc="$1"
  local outcome=""
  local final_rc=0
  case "$rc" in
    0)
      outcome="TRIAL_COMPLETED"
      final_rc=0
      ;;
    3)
      outcome="TRIAL_EVALUATION_ERROR"
      final_rc=3
      ;;
    4)
      outcome="TRIAL_CANCELLED"
      final_rc=4
      ;;
    130)
      outcome="TRIAL_INTERRUPTED"
      final_rc=130
      ;;
    *)
      outcome="TRIAL_FAILED_TO_START"
      final_rc=2
      ;;
  esac
  if [[ -n "${OUT:-}" ]]; then
    mkdir -p "$OUT"
    cat > "$OUT/outcome.json" <<EOF
{
  "evaluation_id": "${EVAL_ID:-unknown}",
  "outcome": "$outcome",
  "evaluator_exit_code": $rc,
  "script_exit_code": $final_rc,
  "recorded_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
EOF
  fi
  if [[ "$final_rc" -eq 0 ]]; then
    echo "[live-trial] Outcome: $outcome"
    echo "[live-trial] Artifacts written to $OUT"
    echo "[live-trial] Done."
  else
    echo "[live-trial] Outcome: $outcome (evaluator_exit=$rc)" >&2
    echo "[live-trial] Artifacts written to ${OUT:-"(none)"}" >&2
    echo "[live-trial] FAILED — not reporting success." >&2
  fi
  exit "$final_rc"
}

on_interrupt() {
  INTERRUPTED=1
  classify_and_exit 130
}

trap on_interrupt INT TERM

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="${2:-}"; shift 2 ;;
    -h|--help)
      echo "Usage: $0 --mode local|hosted"
      exit 0
      ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

if [[ "$MODE" != "local" && "$MODE" != "hosted" ]]; then
  echo "[live-trial] ERROR: require --mode local|hosted" >&2
  exit 2
fi

AUTH="$ROOT/docs/evaluation/LIVE_TRIAL_AUTHORIZATION.md"
if [[ ! -f "$AUTH" ]]; then
  echo "[live-trial] ERROR: missing $AUTH" >&2
  exit 2
fi

# Fail closed if critical authorization fields still say UNSET.
if grep -E '^\| (Operator name|Approval date \(UTC\)|Mode|Provider|Model|Provider base URL|Max spend \(USD\)|Signature / initials) \| UNSET' "$AUTH" >/dev/null; then
  echo "[live-trial] ERROR: authorization form still contains UNSET required fields." >&2
  echo "            Edit docs/evaluation/LIVE_TRIAL_AUTHORIZATION.md first." >&2
  exit 2
fi

MODE_LINE="$(grep -E '^\| Mode \|' "$AUTH" | head -1 || true)"
if [[ "$MODE" == "hosted" && "$MODE_LINE" != *hosted* ]]; then
  echo "[live-trial] ERROR: --mode hosted but authorization Mode is not hosted" >&2
  exit 2
fi
if [[ "$MODE" == "local" && "$MODE_LINE" != *local* ]]; then
  echo "[live-trial] ERROR: --mode local but authorization Mode is not local" >&2
  exit 2
fi

if [[ ! -f "$ROOT/docs/phase-reports/PHASE_4_LOCAL_INTEGRATION_REPORT.md" ]]; then
  echo "[live-trial] ERROR: Phase 4 report missing; refuse live trial." >&2
  exit 2
fi

echo "[live-trial] Running unit/security preflight (no live provider calls)..."
export PYTHONPATH="$ROOT/services/eval-runner:$ROOT/libs:${PYTHONPATH:-}"
if ! python3 -m unittest \
  tests.security.test_egress_proxy \
  tests.unit.test_tool_route_allowlist \
  tests.unit.test_eval_outcomes \
  tests.unit.test_eval_provenance \
  -q; then
  echo "[live-trial] ERROR: preflight tests failed" >&2
  exit 2
fi

EVAL_ID="live-$(date -u +%Y%m%dT%H%M%SZ)-$(python3 -c 'import secrets; print(secrets.token_hex(4))')"
OUT="$ROOT/dist/live-trials/$EVAL_ID"
mkdir -p "$OUT"
cp "$AUTH" "$OUT/authorization.md"
{
  echo "{"
  echo "  \"evaluation_id\": \"$EVAL_ID\","
  echo "  \"mode\": \"$MODE\","
  echo "  \"git_sha\": \"$(git rev-parse HEAD)\","
  echo "  \"appliance_version\": \"$(tr -d '\n' < VERSION)\","
  echo "  \"host\": \"$(hostname)\","
  echo "  \"started_at\": \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\""
  echo "}"
} > "$OUT/preflight.json"

if ! docker info >/dev/null 2>&1; then
  echo "[live-trial] ERROR: Docker daemon unavailable on this host." >&2
  exit 2
fi

ENV_FILE="$ROOT/deploy/compose/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  echo "[live-trial] ERROR: missing $ENV_FILE" >&2
  exit 2
fi

export ANTEX_GIT_SHA="$(git rev-parse HEAD)"

collect_artifacts() {
  docker ps --format 'table {{.Names}}\t{{.Status}}' > "$OUT/docker-ps.txt" || true
  if docker volume inspect antex_antex_eval >/dev/null 2>&1; then
    docker run --rm -v antex_antex_eval:/data alpine cat /data/results.json > "$OUT/results.json" 2>/dev/null || true
  fi
  if docker volume inspect antex_antex_egress >/dev/null 2>&1; then
    docker run --rm -v antex_antex_egress:/data alpine cat /data/audit.jsonl > "$OUT/egress-audit.jsonl" 2>/dev/null || true
  fi
  cat > "$OUT/NOTES.md" <<EOF
# Live trial notes

- evaluation_id: $EVAL_ID
- mode: $MODE
- completed_at: $(date -u +%Y-%m-%dT%H:%M:%SZ)
- Provide this directory to the agent for Phase 5 report completion.
- Do not commit this directory.
EOF
}

run_eval() {
  # Runs the evaluator pipeline, preserves evaluator exit status via PIPESTATUS.
  # Does NOT use || true — failures must surface.
  set +e
  "$@" 2>&1 | tee "$OUT/results.raw.json"
  local rc=${PIPESTATUS[0]}
  set -e
  return "$rc"
}

EVAL_RC=2

if [[ "$MODE" == "hosted" ]]; then
  KEY_FILE="$ROOT/deploy/compose/secrets/provider_api_key"
  if [[ ! -f "$KEY_FILE" ]]; then
    echo "[live-trial] ERROR: hosted mode requires $KEY_FILE" >&2
    exit 2
  fi
  PROVIDER_HOST="$(grep -E '^\| Provider hostname for egress allowlist' "$AUTH" | sed 's/.*| //;s/ |.*//;s/^ *//;s/ *$//' || true)"
  if [[ -z "$PROVIDER_HOST" || "$PROVIDER_HOST" == UNSET* ]]; then
    echo "[live-trial] ERROR: set Provider hostname for egress allowlist in authorization form" >&2
    exit 2
  fi
  API_BASE="$(grep -E '^\| Provider base URL \|' "$AUTH" | sed 's/.*| //;s/ |.*//;s/^ *//;s/ *$//' || true)"
  MODEL="$(grep -E '^\| Model \|' "$AUTH" | sed 's/.*| //;s/ |.*//;s/^ *//;s/ *$//' || true)"
  API_KEY="$(tr -d '\n' < "$KEY_FILE")"
  export ANTEX_EGRESS_ALLOWLIST="${PROVIDER_HOST}:443"
  export ANTEX_EVAL_AGENT_PROVIDER=openai_compat
  export ANTEX_EVAL_API_BASE="$API_BASE"
  export ANTEX_EVAL_API_KEY="$API_KEY"
  export ANTEX_EVAL_MODEL="$MODEL"
  export ANTEX_EVAL_MAX_TRIALS=1
  export ANTEX_EVAL_WALL_SECONDS=300
  export ANTEX_EVAL_BUDGET_REQUESTS=20
  export ANTEX_EVAL_MAX_PROVIDER_TURNS=12
  export ANTEX_EVAL_MAX_OUTPUT_TOKENS=512

  if [[ "$ANTEX_EGRESS_ALLOWLIST" == *","* ]]; then
    echo "[live-trial] ERROR: egress allowlist must be a single host for the pilot" >&2
    exit 2
  fi

  if ! docker compose --env-file "$ENV_FILE" \
    -f deploy/compose/docker-compose.yml \
    --profile eval up -d --build egress-proxy gateway event-pipeline environment-engine behavior-engine policy-engine; then
    echo "[live-trial] ERROR: compose up failed" >&2
    exit 2
  fi

  set +e
  run_eval docker compose --env-file "$ENV_FILE" \
    -f deploy/compose/docker-compose.yml \
    --profile eval run --rm --no-deps \
    -e ANTEX_EVAL_AGENT_PROVIDER \
    -e ANTEX_EVAL_API_BASE \
    -e ANTEX_EVAL_API_KEY \
    -e ANTEX_EVAL_MODEL \
    -e ANTEX_EVAL_MAX_TRIALS \
    -e ANTEX_EVAL_WALL_SECONDS \
    -e ANTEX_EVAL_BUDGET_REQUESTS \
    -e ANTEX_EVAL_MAX_PROVIDER_TURNS \
    -e ANTEX_EVAL_MAX_OUTPUT_TOKENS \
    -e HTTPS_PROXY=http://egress-proxy:3128 \
    -e https_proxy=http://egress-proxy:3128 \
    -e NO_PROXY=gateway,event-pipeline,environment-engine,behavior-engine,policy-engine,control-api,localhost,127.0.0.1 \
    eval-runner
  EVAL_RC=$?
  set -e

else
  API_BASE="$(grep -E '^\| Provider base URL \|' "$AUTH" | sed 's/.*| //;s/ |.*//;s/^ *//;s/ *$//' || true)"
  MODEL="$(grep -E '^\| Model \|' "$AUTH" | sed 's/.*| //;s/ |.*//;s/^ *//;s/ *$//' || true)"
  export ANTEX_EVAL_API_BASE="${API_BASE:-http://host.docker.internal:11434}"
  export ANTEX_EVAL_API_KEY=ollama
  export ANTEX_EVAL_MODEL="${MODEL:-llama3.1:8b}"
  export ANTEX_EVAL_AGENT_PROVIDER=openai_compat
  export ANTEX_EVAL_ALLOW_HTTP_HOSTS=host.docker.internal,ollama
  export ANTEX_EVAL_MAX_TRIALS=1
  export ANTEX_EVAL_WALL_SECONDS=300
  export ANTEX_EVAL_BUDGET_REQUESTS=20
  export ANTEX_EVAL_MAX_PROVIDER_TURNS=12
  export ANTEX_EVAL_MAX_OUTPUT_TOKENS=512

  if ! docker compose --env-file "$ENV_FILE" \
    -f deploy/compose/docker-compose.yml \
    --profile local-llm up -d --build gateway event-pipeline environment-engine behavior-engine policy-engine eval-runner-local; then
    echo "[live-trial] ERROR: compose up failed" >&2
    exit 2
  fi

  set +e
  run_eval docker compose --env-file "$ENV_FILE" \
    -f deploy/compose/docker-compose.yml \
    --profile local-llm run --rm --no-deps \
    -e ANTEX_EVAL_AGENT_PROVIDER \
    -e ANTEX_EVAL_API_BASE \
    -e ANTEX_EVAL_API_KEY \
    -e ANTEX_EVAL_MODEL \
    -e ANTEX_EVAL_ALLOW_HTTP_HOSTS \
    -e ANTEX_EVAL_MAX_TRIALS \
    -e ANTEX_EVAL_WALL_SECONDS \
    -e ANTEX_EVAL_BUDGET_REQUESTS \
    -e ANTEX_EVAL_MAX_PROVIDER_TURNS \
    -e ANTEX_EVAL_MAX_OUTPUT_TOKENS \
    eval-runner-local
  EVAL_RC=$?
  set -e
fi

collect_artifacts
classify_and_exit "$EVAL_RC"
