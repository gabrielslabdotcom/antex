# Antex — Reference Architecture

## 1. Logical Planes

Antex is organized into four strictly separated logical planes:

```mermaid
flowchart TB
  subgraph mgmtPlane [Management Plane - Operator Only]
    adminUI[Admin UI]
    controlAPI[Control API]
    auditStore[Audit & Config Store]
  end

  subgraph deceptionPlane [Deception Data Plane - Untrusted Edge]
    gateway[Ingress Gateway]
    adapters[Protocol Adapters - HTTP/JSON, Gated MCP]
    envEngine[Synthetic Environment Engine]
  end

  subgraph intelPlane [Intelligence Plane - Internal]
    eventPipe[Event Pipeline & Hash Chain]
    behaviorEngine[Explainable Behavior Engine]
    policyEngine[Bounded Policy Engine]
    evidenceStore[Append-Oriented Evidence Store]
  end

  subgraph evalPlane [Evaluation Plane - Isolated Lab Only]
    evalRunner[Evaluation Runner]
    testAgents[Benign & Adversarial Test Harness]
  end

  adminUI --> controlAPI
  controlAPI --> auditStore
  controlAPI -.->|Read-only telemetry / policy push| policyEngine
  controlAPI -.->|Scenario activation| envEngine

  gateway --> adapters
  adapters --> envEngine
  gateway --> eventPipe
  eventPipe --> evidenceStore
  eventPipe --> behaviorEngine
  behaviorEngine --> policyEngine
  policyEngine --> gateway

  evalRunner --> testAgents
  testAgents -.->|Lab deception traffic| gateway
```

### Plane Responsibilities
1. **Management Plane:** Admin UI, Control API, authentication, RBAC, configuration, scenario lifecycle, policy management, kill switch, audit trail. **Never reachable from agent-facing interfaces.**
2. **Deception Data Plane:** Ingress gateway, protocol adapters (MVP: HTTP/JSON; MCP HTTP transport gated on full spec), synthetic environment engine, bounded latency/size shaping. **Default-deny outbound egress; no route to production.**
3. **Intelligence Plane:** Event normalization, hash-chained persistence, explainable rule-based behavioral feature extraction, bounded policy selection, optional allowlisted SIEM export.
4. **Evaluation Plane:** Isolated lab harness for benign and adversarial test clients, blind detection measurement, consistency checks, and resource/latency profiling.

## 2. Service Boundaries and Trust Levels

| Service | Responsibility | Trust Level | Network Attachment |
|---|---|---|---|
| `gateway` | Terminates agent-facing traffic, enforces size/rate/concurrency/budget caps | Untrusted edge | `deception`, `internal-bus` |
| `protocol-adapters` | Implements HTTP/JSON (and gated MCP) framing | Restricted workload | `internal-bus` |
| `environment-engine` | Serves versioned synthetic organization graph and state | Restricted workload | `internal-bus` |
| `behavior-engine` | Computes explainable features from observable events | Internal | `internal-bus` |
| `policy-engine` | Selects allowlisted response profile within hard budgets | Internal | `internal-bus` |
| `event-pipeline` | Normalizes, redacts, hash-chains, and persists events | Internal | `internal-bus`, `telemetry` (optional) |
| `control-api` | Operator administration, RBAC, scenario activation, kill switch | Management only | `mgmt`, `internal-bus` (admin control) |
| `admin-ui` | Human operator web interface | Management only | `mgmt` |
| `eval-runner` | Runs blind evaluation suites | Isolated lab only | `eval-lab` |

## 3. Request Processing Sequence

```mermaid
sequenceDiagram
  participant Agent as Untrusted Agent
  participant GW as Ingress Gateway
  participant EP as Event Pipeline
  participant BE as Behavior Engine
  participant PE as Policy Engine
  participant EE as Environment Engine

  Agent->>GW: HTTP/JSON Request (deception interface)
  GW->>GW: Assign session_id & correlation_id
  GW->>GW: Enforce size, depth, rate, concurrency, kill-switch
  GW->>EP: Emit request.received (redacted metadata)
  EP->>BE: Update observable session features
  BE->>PE: Provide explainable feature vector & score
  PE->>GW: Return allowlisted engagement policy + budget check
  GW->>EE: Query versioned synthetic entity graph
  EE->>GW: Deterministic synthetic response
  GW->>GW: Apply bounded delay & max_response_bytes cap
  GW->>EP: Emit policy.selected & response.sent (hash-chained)
  GW->>Agent: HTTP/JSON Response
```

## 4. Network Topology & Host Deployment

Antex deploys first as a single-node virtual appliance on **Ubuntu Server LTS** (Ubuntu 26.04.1 LTS, single physical NIC such as `eth0` on a dedicated appliance VM at e.g. `192.0.2.10/24` in lab diagrams) using **Docker Compose**.

```mermaid
flowchart LR
  subgraph host [Ubuntu Host - appliance]
    subgraph fw [Host Firewall - UFW/nftables]
      mgmtPort[Management Ports - Operator Allowlist Only]
      decPort[Deception Ports - Agent-Facing Listener]
    end
    subgraph dockerNets [Docker Compose Networks]
      mgmtNet[mgmt network - internal]
      decNet[deception network - egress deny]
      busNet[internal-bus - no external route]
      telNet[telemetry network - optional allowlist]
    end
  end
  mgmtPort --> mgmtNet
  decPort --> decNet
```

- **Logical separation on single-NIC host (Phase 1):** Dedicated Docker Compose networks (`mgmt`, `deception`, `internal-bus`, optional `telemetry`) combined with host firewall rules restricting management ports to operator IPs and denying outbound egress from `deception` workloads.
- **Physical separation (optional):** Additional NICs or VLAN sub-interfaces can be bound to `mgmt` and `deception` without changing container architecture.
- **Hard container boundaries:** No Docker socket mounts, non-root users, read-only root filesystems where possible, dropped Linux capabilities, and explicit CPU/memory/PID limits.

## 5. Synthetic Environment Graph Model

The synthetic organization is represented as an immutable, versioned directed graph validated before activation:
- **Entities:** Organization, Departments, Users, Service Identities, Hosts, Services, APIs, Synthetic Records, Documents, Roles/Permissions, Synthetic Tokens (`antex_syn_*`), Network Zones, Historical Events.
- **Required Entity Metadata:** `entity_id`, `entity_type`, `attributes`, `provenance` (`generated` | `scenario_seed` | `operator_authored`), `valid_from`, `valid_until`, `visibility_rules`, `version`.
- **Referential Integrity:** All relationship edges (`source_id`, `target_id`) must resolve to existing entities in the same graph version. Responses must not invent entities outside the graph unless updated transactionally.
