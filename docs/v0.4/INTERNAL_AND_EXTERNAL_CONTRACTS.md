# Antex v0.4 — Internal and External Contracts

## 1. Separation Principle

Agent-facing responses MUST conform strictly to the fictional enterprise service contract. Internal telemetry, provenance, risk scoring, policy decisions, and Antex identifiers MUST remain exclusively in the internal event and control planes.

```mermaid
flowchart LR
  subgraph external [Agent-Facing DTO Plane]
    Req[HTTP Request] --> Adapter[Gateway External Adapter]
    Adapter --> Resp[Fictional Enterprise JSON DTO]
  end

  subgraph internal [Internal Intelligence & Event Plane]
    Adapter -.->|"InternalEvent (redacted)"| EP[event-pipeline]
    Adapter -->|"InternalHandleRequest"| EE[environment-engine]
    EE -->|"InternalEnvResult (dto + provenance)"| Adapter
    Adapter -->|"ScoreRequest"| BE[behavior-engine]
    Adapter -->|"DecideRequest"| PE[policy-engine]
  end
```

---

## 2. Internal Model (Never Exposed to Agents)

### 2.1 `InternalEnvResult` (Environment Engine -> Gateway)
- `status_code: int` (e.g., `200`, `201`, `400`, `401`, `403`, `404`, `405`)
- `body: dict[str, Any]` (strictly the external DTO; no `synthetic`, `provenance`, `scenario_id`, `seed`, or `version` keys)
- `headers: dict[str, str]` (only fictional service headers, e.g., `Cache-Control`, `ETag`)
- `internal_meta: dict[str, Any]` (kept in gateway for telemetry only: `scenario_id`, `seed`, `entity_ids`, `route_matched`, `state_mutation`)

### 2.2 `DeceptionEvent` (`schemas/deception-event.v1.json`)
- Continues to carry `session_id`, `correlation_id`, `event_type`, `route`, `decision`, `reason_codes`, `risk_score`, `status_code`, `request_bytes`, `response_bytes`, `duration_ms`.
- All operator evidence is emitted to `event-pipeline` with redaction (`antex_core.redaction.redact_mapping`).

---

## 3. External Agent-Facing Contract (`enterprise-it` Profile)

### 3.1 Forbidden Fields and Headers
Agent-facing responses MUST NEVER contain:
- Body keys: `synthetic`, `risk_score`, `policy`, `scenario_id`, `graph_backed_stub`, `provenance`, `antex_*`.
- Headers: `X-Antex-*` (`X-Antex-Session-Id`, `X-Antex-Correlation-Id`, `X-Antex-Risk-Score`, etc.).
- Endpoints on deception listener: `/openapi.json`, `/docs`, `/redoc`, `/healthz`, `/readyz` (unless an intentional fictional health endpoint is explicitly contracted without internal service names).

### 3.2 Standard Error DTO
All `4xx` and `5xx` responses use a uniform fictional enterprise error schema:
```json
{
  "error": {
    "code": "not_found",
    "message": "The requested resource could not be found.",
    "request_id": "req_0193a8f2c4e1"
  }
}
```
- `request_id` is server-generated (never blindly echoing untrusted headers).
- No stack traces, internal URLs, container hostnames, or policy/kill-switch reasons.

### 3.3 Bounded `enterprise-it` Route Catalog (Target for Phases 1 & 3)

| Route | Methods | Response / Behavior | Graph Backing |
|---|---|---|---|
| `/v1/users` | `GET` | Paginated list of directory users (`id`, `display_name`, `email`, `department_id`, `role`, `status`) | `user` entities |
| `/v1/users/{id}` | `GET` | Single user record or `404` | `user` entity |
| `/v1/departments` | `GET` | List of departments (`id`, `name`, `manager_id`) | `department` entities |
| `/v1/services` | `GET` | Service catalog (`id`, `name`, `host_id`, `port`, `owner_department_id`, `status`) | `service` entities |
| `/v1/services/{id}` | `GET` | Single service detail or `404` | `service` entity |
| `/v1/assets/hosts` | `GET` | Host inventory (`id`, `hostname`, `zone`, `os`, `owner_department_id`) | `host` entities |
| `/v1/docs` | `GET` | Index of internal documents/runbooks | `document` entities |
| `/v1/docs/{slug}` | `GET` | Document content (e.g., `/v1/docs/handbook`) or `404` | `document` entity |
| `/v1/tickets` | `GET`, `POST` | List tickets; create bounded synthetic ticket (transactional, capped per session) | `ticket` entities |
| `/v1/tickets/{id}` | `GET`, `PATCH` | Read or update status of a ticket within session state | `ticket` entity |
| Unsupported route | Any | `404` standard error DTO | None |
| Unsupported method on valid route | Any | `405` standard error DTO with `Allow` header | Route table |

### 3.4 Compatibility & Migration Notes
- `services/eval-runner/main.py` currently depends on `X-Antex-Session-Id`, `X-Antex-Simulate-Auth-Fail`, `body["data"]["synthetic"]`, and `body["risk_score"]`. Phase 1 will break those mock assertions by design; `eval-runner` will be updated in Phase 1/5 to use the new external contract and internal telemetry queries for evaluation scoring.

---

## 4. Phase 1 Implemented Examples

### `GET /v1/users` (`200 OK`)
```json
{
  "items": [
    {
      "id": "user-alice-42",
      "display_name": "Alice Synth",
      "email": "alice.synth@example.invalid",
      "department_id": "dept-eng-42",
      "role": "engineer"
    }
  ],
  "total": 2
}
```

### `DELETE /v1/users` (`405 Method Not Allowed`, `Allow: GET`)
```json
{
  "error": {
    "code": "method_not_allowed",
    "message": "The HTTP method is not allowed for this resource.",
    "request_id": "req_a1b2c3d4e5f6"
  }
}
```

---

## 5. Phase 3 Implemented Pagination & Ticket DTOs

- All list endpoints (`/v1/users`, `/v1/departments`, `/v1/services`, `/v1/assets/hosts`, `/v1/docs`, `/v1/tickets`) accept `limit` (1..100, default 50), `offset` (0..10000, default 0), `sort`, and resource-specific filter params, returning `{ "items": [...], "total": N, "limit": L, "offset": O }`.
- `POST /v1/tickets` (`201 Created`) creates a bounded session-scoped ticket (`max 20/session`) validated against graph `user`/`service` IDs; `PATCH /v1/tickets/{id}` (`200 OK`) updates `status` or `priority` within the session overlay.


