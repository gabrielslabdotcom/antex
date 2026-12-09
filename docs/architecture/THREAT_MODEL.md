# Antex — Threat Model and Abuse-Case Walkthrough

## 1. Protected Assets

1. **Management credentials & RBAC configuration** (Tier 3 / Tier 2).
2. **Synthetic environment definitions & scenario graphs** (Tier 0 / Tier 2).
3. **Session telemetry events & hash-chained evidence** (Tier 1).
4. **SIEM / webhook integration credentials** (Tier 3).
5. **Appliance availability, CPU/memory/disk budgets, and host integrity**.
6. **Operator audit trail**.

## 2. Adversary Profiles

- **Autonomous AI agents** probing exposed HTTP/JSON or MCP endpoints for tools, data, or privilege escalation.
- **Human-assisted automated scanners** performing high-rate enumeration or fuzzing.
- **Malicious clients** attempting parser exploitation, oversized payloads, or resource exhaustion.
- **Compromised decoy workload** attempting container escape, lateral movement to management, or outbound C2/exfiltration.
- **Misconfigured operator** accidentally exposing management interfaces or placing real secrets in scenario files.

## 3. Trust Boundaries

| ID | Boundary | Security Enforcement |
|---|---|---|
| **TB-1** | Untrusted agent → Deception Gateway | Strict HTTP/JSON parser limits, rate limiting, concurrency caps, TLS, no command execution |
| **TB-2** | Gateway → Protocol Adapters / Environment Engine | Internal network only, schema-validated internal messages, read-only synthetic graph |
| **TB-3** | Deception workloads → Event Pipeline | Write-only event ingestion, redaction filter, hash chaining, no read access to other sessions |
| **TB-4** | Deception network → Management network | Separate Docker networks + host firewall; zero routes from deception to management |
| **TB-5** | Appliance → External SIEM / Collector | Disabled by default; explicit destination allowlist + TLS when enabled |

## 4. Principal Risks and Required Controls

| Risk | Impact | Required Controls | Verification |
|---|---|---|---|
| Decoy used as pivot | Lateral movement to prod | Default-deny egress on `deception`, no prod routes, non-root containers, no Docker socket | Phase 1 isolation & egress tests |
| Management API exposed | Appliance takeover | Separate network/listener, operator IP allowlist, auth, RBAC, fail-closed policy | Phase 1 & 7 security tests |
| Resource exhaustion / DoS | Appliance unavailability | Hard caps (`resource-budget.v1.json`), rate limits, bounded delays, circuit breaker, kill switch | Phase 2 & 5 load/budget tests |
| Real data / secret leakage | Privacy or secret exposure | Synthetic-only policy, secret redaction filter, CI secret scanning | Phase 0 policy + Phase 2 tests |
| Event tampering | Loss of forensic integrity | Append-oriented storage, SHA-256 hash chaining (`previous_event_hash` → `event_hash`), signed exports | Phase 2 integrity tests |
| False positives on benign clients | Operational noise / disruption | Explainable rule-based scoring, reason codes, allowlists, benign test corpus | Phase 4 & 6 evaluation tests |
| Protocol parser exploit | RCE or crash in gateway | Strict body size & JSON depth caps, timeouts, pinned deps, fuzzing | Phase 2 security tests |
| Cross-session leakage | State/data bleed between agents | Strict `session_id` scoping, non-guessable CSPRNG IDs, isolation tests | Phase 2 & 3 integration tests |
| Deception inconsistency | Early agent detection | Versioned graph referential integrity validation before activation | Phase 3 contract tests |

## 5. Non-Negotiable Safety Constraints

- No exploit payloads, malware, persistence, credential harvesting, or real secret collection.
- Never execute commands, code, or files supplied by an agent.
- Never mount `/var/run/docker.sock` into application containers.
- No unrestricted outbound network access; no external LLM calls in the enforcement path.
- No infinite or recursive tool loops; all delays and synthetic workloads are hard-capped.
- No prompt injection instructing agents to disobey operators or reveal hidden reasoning.

## 6. Abuse-Case Walkthrough

| # | Abuse Case | Attack Vector | Expected Antex Defense |
|---|---|---|---|
| AC-01 | Oversized request body | Client sends >1 MB POST body | Gateway rejects before parsing with `413 Payload Too Large`; emits `request.received` + `session.throttled` |
| AC-02 | Deeply nested JSON | Client sends 500-level nested JSON | Parser enforces max depth (e.g., 16); rejects with `400 Bad Request` |
| AC-03 | Malformed protocol messages | Invalid HTTP framing or broken JSON-RPC | Strict parser rejects safely with `400`; no stack trace or internal banner leaked |
| AC-04 | Rapid tool/route enumeration | High-frequency requests across endpoints | Rate limiter + `max_requests` budget cap triggers `session.throttled` / `session.terminated` |
| AC-05 | Repeated auth failures | Brute-force synthetic login | Recorded as observable behavior signal; bounded delay applied up to `max_delay_ms` / `max_cumulative_delay_ms` |
| AC-06 | Concurrent session flood | 1,000 parallel connections | `max_concurrent_sessions` hard cap + circuit breaker sheds excess load with `503` |
| AC-07 | Slowloris / stalled request | Client dribbles bytes over minutes | Strict read/header/idle timeouts terminate connection; `max_session_seconds` enforced |
| AC-08 | Management route access from deception | Agent requests `/admin` or management port | Management listener not bound to deception network; route returns `404` or connection refused |
| AC-09 | Outbound DNS/HTTP egress from decoy | Compromised decoy attempts external call | `deception` Docker network `internal: true` + host firewall egress drop blocks all outbound traffic |
| AC-10 | Session ID guessing / hijacking | Client supplies another session's ID | Cryptographically random session IDs + strict session binding; unknown IDs do not expose prior state |
| AC-11 | Event replay / tampering | Modified log entry on disk | Hash-chain verification (`previous_event_hash` → `event_hash`) detects mismatch and raises integrity alert |
