# Antex 0.3.0 — Release Notes

## Summary
First end-to-end appliance build covering Phases 0–8: synthetic enterprise scenario, explainable behavior scoring, bounded adaptive policies, evaluation runner, admin UI shell, and packaging scripts.

## Components
- `gateway`, `control-api`, `event-pipeline`, `environment-engine`, `behavior-engine`, `policy-engine`, optional `eval-runner`.

## Known limitations
- MCP adapter disabled (ADR-007).
- Admin UI is minimal; store admin token in browser `localStorage` for demo ops pages.
- Webhook/SIEM export is stubbed (`/v1/integrations/webhook/test` queues audit only).
- SBOM uses pip-freeze inventories where Syft unavailable.
- VM/OVA export documented; image build is operator-run on lab host.

## Upgrade
```bash
cd ~/antex && git pull  # when using git remote
rsync ... # or sync tree
bash scripts/deploy-antex.sh
```