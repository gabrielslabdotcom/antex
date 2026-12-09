#!/usr/bin/env bash
set -euo pipefail
BASE="${BASE_URL:-http://127.0.0.1:9080}"
echo "[p2] POST ingress"
curl -fsS -X POST "$BASE/v1/tools/list" \
  -H "Content-Type: application/json" \
  -d '{"probe":true}'
echo ""
echo "[p2] oversized payload should 413"
python3 - <<'PY' > /tmp/big.json
print("{" + "a"*70000 + ":1}")
PY
code=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$BASE/v1/tools/list" \
  -H "Content-Type: application/json" --data-binary @/tmp/big.json)
test "$code" = "413" && echo "PASS 413" || { echo "FAIL expected 413 got $code"; exit 1; }
echo "[p2] malformed json should 400"
code=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$BASE/v1/tools/list" -H "Content-Type: application/json" -d '{bad')
test "$code" = "400" && echo "PASS 400" || { echo "FAIL expected 400 got $code"; exit 1; }
echo "[p2] smoke tests OK"