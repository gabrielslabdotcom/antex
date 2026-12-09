#!/usr/bin/env bash
set -euo pipefail

# Antex Phase 1 idempotent host bootstrap for Ubuntu Server LTS (tested on 26.04.1 LTS)
# Set MGMT_ALLOW_CIDR to your operator management subnet (example uses RFC 5737 documentation range).
MGMT_ALLOW_CIDR="${MGMT_ALLOW_CIDR:-192.0.2.0/24}"

echo "[antex] Updating apt index and installing prerequisites..."
sudo apt-get update -y
sudo apt-get install -y ca-certificates curl gnupg ufw

if ! command -v docker >/dev/null 2>&1; then
  echo "[antex] Installing Docker Engine and Compose plugin..."
  sudo apt-get install -y docker.io docker-compose-v2
  sudo systemctl enable --now docker
else
  echo "[antex] Docker already installed: $(docker --version)"
fi

if ! groups "$USER" | grep -q '\bdocker\b'; then
  echo "[antex] Adding $USER to docker group..."
  sudo usermod -aG docker "$USER"
fi

echo "[antex] Configuring UFW firewall (mgmt allowlist: ${MGMT_ALLOW_CIDR})..."
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow from "${MGMT_ALLOW_CIDR}" to any port 9443 proto tcp comment "Antex Management API"
sudo ufw allow from "${MGMT_ALLOW_CIDR}" to any port 9080 proto tcp comment "Antex Deception Gateway"
sudo ufw --force enable
sudo ufw status verbose

WAZUH_GID="$(getent group wazuh | cut -d: -f3 || true)"
echo "[antex] Preparing host access log directory for control-api + Wazuh..."
sudo mkdir -p /var/log/antex
if [[ -n "${WAZUH_GID}" ]]; then
  sudo chown 10001:"${WAZUH_GID}" /var/log/antex
else
  sudo chown 10001:10001 /var/log/antex
  sudo chmod 755 /var/log/antex
fi
sudo chmod 2775 /var/log/antex 2>/dev/null || sudo chmod 775 /var/log/antex

echo "[antex] Bootstrap complete."
