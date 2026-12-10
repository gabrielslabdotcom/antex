# Antex Release Notes

## v0.4.0-phase6 (Hardening Candidate — Pending Operator Acceptance)

### Tested Capabilities (Verified in Local CI)
- **Clean agent boundary (Phase 1):** Agent-facing DTOs strip `synthetic`, `risk_score`, `policy`, `scenario_id`, and `X-Antex-*` headers; `/openapi.json`, `/docs`, `/redoc`, `/healthz`, `/readyz` disabled on deception listener.
- **Gateway & session safety (Phase 2):** Streaming body-size/timeout limits, CSPRNG server-owned sessions (`enterprise_sess`), bounded LRU/rate/concurrency caps, kill-switch re-checks.
- **Coherent synthetic enterprise environment (Phase 3):** Deterministic Northwind `enterprise-it` graph with referential integrity, pagination/filtering, and session-scoped ticket `GET`/`POST`/`PATCH`.
- **Observable behavior & bounded adaptation (Phase 4):** Removed production test hooks (`X-Antex-Simulate-Auth-Fail`, `probe_schema`); real post-environment signals (`404` invalid refs, `405` method anomalies, `401` ticket auth denials, malformed JSON), exponential decay, fail-closed policy validation, and bounded deterministic delay jitter.
- **Provider-neutral evaluation harness (Phase 5):** `AgentAdapter` interface, versioned manifest/trial schemas, artifact redaction, secret-leak assertion, and honest `NOT_RUN` labeling when no autonomous provider is configured.
- **Management & deployment hardening (Phase 6):** Loopback-first published bind defaults (`127.0.0.1`), server-side management sessions (`HttpOnly`, `Secure`, `SameSite=Strict` cookie + CSRF + logout; zero `localStorage` usage), management CIDR allowlist middleware (`ANTEX_MGMT_ALLOW_CIDRS`), backup and SHA-256 checksum scripts.

### Planned / Not Yet Executed in CI
- **Autonomous AI-agent pilot (Track C):** `NOT RUN` in CI; requires operator-supplied authorized provider credentials in an isolated lab.
- **Host-level runtime egress-deny (`iptables`) & reboot/upgrade drills:** Documented operator procedures; not executed in unprivileged CI.
- **OVA / OVF / Proxmox appliance images:** Not built in this repository; single-node Docker Compose deployment only.
