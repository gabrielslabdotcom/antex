#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

# Runtime isolation and hardening verification (run on Ubuntu host with stack up)
COMPOSE_FILE="${COMPOSE_FILE:-deploy/compose/docker-compose.yml}"

echo "[iso] 0. Ensure deception egress deny iptables rules are applied..."
bash "$ROOT_DIR/deploy/hardening/antex-egress-deny.sh"

echo "[iso] 1. Verify non-root users..."
for svc in antex-control-api antex-gateway; do
  uid="$(docker inspect -f '{{.Config.User}}' "$svc")"
  echo "  $svc user=$uid"
  if [[ "$uid" == "0" || "$uid" == "root" || -z "$uid" ]]; then
    echo "[iso] FAIL: $svc running as root!"
    exit 1
  fi
done

echo "[iso] 2. Verify no docker.sock mounted..."
if docker inspect antex-control-api antex-gateway | grep -q 'docker.sock'; then
  echo "[iso] FAIL: docker.sock mount detected!"
  exit 1
fi

echo "[iso] 3. AC-09: Verify egress denied from gateway container..."
if docker exec antex-gateway python3 -c "import urllib.request; urllib.request.urlopen('http://1.1.1.1', timeout=3)" 2>/dev/null; then
  echo "[iso] FAIL: gateway has outbound internet egress!"
  exit 1
else
  echo "  PASS: gateway outbound egress blocked."
fi

echo "[iso] 4. AC-08: Verify management API unreachable from gateway container..."
if docker exec antex-gateway python3 -c "import urllib.request; urllib.request.urlopen('http://antex-control-api:9443/healthz', timeout=3)" 2>/dev/null; then
  echo "[iso] FAIL: gateway reached control-api!"
  exit 1
else
  echo "  PASS: control-api unreachable from gateway."
fi

echo "[iso] 5. Verify health endpoints on host..."
curl -fsS http://127.0.0.1:9443/healthz && echo ""
curl -fsS http://127.0.0.1:9080/healthz && echo ""

echo "[iso] All runtime isolation tests PASSED."
