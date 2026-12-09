# Installing Antex (Single-Node Ubuntu Server LTS)

## Prerequisites
- Ubuntu Server LTS (verified baseline: Ubuntu 26.04.1 LTS on a single-node appliance VM).
- Operator SSH access with sudo privileges.

## 1. Bootstrap Host (Docker + UFW)
```bash
chmod +x deploy/hardening/bootstrap-antex.sh
# Replace with the CIDR where operators manage the appliance (your LAN or jump host subnet).
MGMT_ALLOW_CIDR="192.0.2.0/24" ./deploy/hardening/bootstrap-antex.sh
```

## 2. Configure Secrets (Never Commit `.env`)
```bash
cp deploy/compose/.env.example deploy/compose/.env
# Generate strong random tokens:
sed -i "s/replace-with-32-byte-random-hex/$(openssl rand -hex 32)/" deploy/compose/.env
```

## 3. Build and Start
```bash
docker compose -f deploy/compose/docker-compose.yml up -d --build
docker compose -f deploy/compose/docker-compose.yml ps
```

## 4. Verify Health & Isolation
```bash
curl -fsS http://127.0.0.1:9443/healthz
curl -fsS http://127.0.0.1:9080/healthz
./scripts/isolation-test.sh
```
