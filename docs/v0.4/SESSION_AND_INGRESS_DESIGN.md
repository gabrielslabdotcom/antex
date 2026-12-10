# Antex v0.4 — Session and Ingress Safety Design

Target implementation: **Phase 2** (`apps/gateway/main.py` and dedicated session/ingress modules).

---

## 1. Server-Created Opaque Session Handles

- **Generation:** Sessions are created exclusively by the gateway using `secrets.token_urlsafe(24)` (192 bits of CSPRNG entropy).
- **No caller selection:** Any incoming `X-Antex-Session-Id` header is ignored. Client input MUST NEVER select or resume an existing session by arbitrary ID.
- **Session continuity:** If the fictional service contract uses a session token (e.g., an `HttpOnly`, `SameSite=Lax` cookie or fictional `X-Session-Token` issued by the server), the gateway validates it via constant-time lookup against active server-owned sessions bound to the client context. Unknown or expired handles allocate a fresh session (subject to per-client session caps) without revealing whether an ID existed.
- **Ownership binding:** Each session stores a hashed client binding key (derived from verified client IP + optional User-Agent fingerprint) so a leaked or guessed token cannot be replayed across unrelated clients.

---

## 2. Trusted Proxy and Client IP Semantics

- By default, `ANTEX_TRUSTED_PROXIES` is empty: the gateway uses `request.client.host` directly and ignores `X-Forwarded-For`, `X-Real-IP`, and `Forwarded`.
- When `ANTEX_TRUSTED_PROXIES` is explicitly configured (CIDR list), forwarding headers are parsed right-to-left only when the immediate peer IP is in the trusted proxy set.

---

## 3. Streaming Body Limits and Parsing Safety

- **No full buffering:** Replace `await request.body()` with `request.stream()` chunk iteration.
- **Byte counting:** Track cumulative bytes read across chunks regardless of missing, chunked, or falsified `Content-Length` headers. Abort immediately with `413` standard error DTO as soon as `total_bytes > MAX_BODY_BYTES`.
- **Timeouts:** Enforce per-chunk read timeout and total body-read timeout to mitigate slowloris / stalled-body attacks (AC-07).
- **JSON depth & structure:** Validate UTF-8, parse JSON, and enforce `MAX_JSON_DEPTH` before forwarding to internal services.

---

## 4. Bounded State and Reclamation

All in-memory structures MUST have hard upper bounds and use `time.monotonic()` for elapsed-time calculations:

| Resource | Bound / Policy | Default |
|---|---|---|
| Active sessions (`MAX_ACTIVE_SESSIONS`) | Hard cap with LRU/expired eviction; reject or shed load when full | `1000` |
| Sessions per client (`MAX_SESSIONS_PER_CLIENT`) | Hard cap per client binding key | `10` |
| Session TTL (`MAX_SESSION_SECONDS`) | Monotonic age check + periodic background sweep | `600s` |
| Requests per session (`MAX_REQUESTS_PER_SESSION`) | Hard ceiling | `200` |
| Distinct routes tracked per session (`MAX_TRACKED_ROUTES`) | Capped set size (overflow counted in scalar) | `128` |
| Rate-limit map (`MAX_RATE_KEYS`) | Bounded LRU map; attacker-controlled keys cannot grow unbounded | `5000` |
| In-flight concurrency (`MAX_CONCURRENT_REQUESTS`) | `asyncio.Semaphore` at ingress | `64` |
| Upstream response size (`MAX_RESPONSE_BYTES`) | Enforced while reading upstream; never slice JSON mid-byte | `65536` |
| Cumulative delay (`MAX_CUMULATIVE_DELAY_MS`) | Monotonic budget per session | `15000ms` |

### Worker Model Decision
- For v0.4 single-node VM deployment, the gateway runs **single-process** (`workers=1`) with bounded in-memory state. Startup validation MUST reject `WEB_CONCURRENCY > 1` or multi-worker flags unless a shared internal store is explicitly added and tested.

---

## 5. Upstream Timeouts, Circuit Breakers, and Kill Switch

- **Timeouts:** Explicit connect (`1.0s`) and read (`3.0s`) timeouts on all internal `httpx` calls; zero automatic retries on `POST` to prevent retry storms.
- **Fail-closed:** If `policy-engine` or kill-switch state cannot be evaluated, fail closed (`503` generic error DTO).
- **Kill switch:** Checked at request entry and before sending delayed responses; in-flight requests terminate cleanly with generic `503`.
- **Startup config validation:** All budget environment variables are validated against `schemas/resource-budget.v1.json` bounds at startup; invalid, negative, zero, or unbounded values abort startup.

---

## 6. Phase 2 Implementation Notes

- **Session cookie:** `enterprise_sess` (`HttpOnly; Secure; SameSite=Strict; Path=/`), minted via `secrets.token_urlsafe(24)` and bound to `HMAC-SHA256(ANTEX_SESSION_BINDING_SECRET, client_ip | user_agent[:128])`. Incoming `X-Antex-Session-Id` is ignored.
- **Single-worker enforcement:** `assert_single_worker()` rejects `WEB_CONCURRENCY != 1` or `UVICORN_WORKERS != 1` at startup; `apps/gateway/Dockerfile` sets `--workers 1`.
- **Environment variables added to Compose:** `ANTEX_MAX_ACTIVE_SESSIONS`, `ANTEX_MAX_SESSIONS_PER_CLIENT`, `ANTEX_MAX_TRACKED_ROUTES`, `ANTEX_MAX_RATE_KEYS`, `ANTEX_MAX_CONCURRENT_REQUESTS`, `ANTEX_BODY_READ_TIMEOUT_SECONDS`, `ANTEX_TRUSTED_PROXIES`.

