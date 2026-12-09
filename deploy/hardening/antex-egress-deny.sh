#!/usr/bin/env bash
# Drop outbound traffic from Antex deception-plane containers to non-routable/docker-local targets only.
set -euo pipefail

DECEPTION_CONTAINERS=(antex-gateway)

insert_egress_rules() {
  local ip="$1"
  local comment="$2"
  # Allow communication within typical Docker/private lab ranges, drop everything else.
  sudo /usr/sbin/iptables -C DOCKER-USER -s "$ip" -j DROP -m comment --comment "$comment" 2>/dev/null && return 0
  sudo /usr/sbin/iptables -I DOCKER-USER -s "$ip" -d 172.16.0.0/12 -j RETURN -m comment --comment "${comment}-allow-docker"
  sudo /usr/sbin/iptables -I DOCKER-USER -s "$ip" -d 192.168.0.0/16 -j RETURN -m comment --comment "${comment}-allow-lan"
  sudo /usr/sbin/iptables -I DOCKER-USER -s "$ip" -d 10.0.0.0/8 -j RETURN -m comment --comment "${comment}-allow-rfc1918-10"
  sudo /usr/sbin/iptables -I DOCKER-USER -s "$ip" -j DROP -m comment --comment "$comment"
}

for name in "${DECEPTION_CONTAINERS[@]}"; do
  if ! docker inspect "$name" >/dev/null 2>&1; then
    echo "[egress] skip: container $name not running"
    continue
  fi
  ip="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "$name" | awk '{print $1}')"
  if [[ -z "$ip" ]]; then
    echo "[egress] skip: no IP for $name"
    continue
  fi
  insert_egress_rules "$ip" "antex-egress-deny-${name}"
  echo "[egress] enforced egress deny for $name ($ip)"
done