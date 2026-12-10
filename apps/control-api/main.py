import hashlib
import hmac
import json
import os
import pathlib
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from jsonschema import Draft202012Validator
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from antex_core.admin_session import (
    AdminSessionStore,
    hash_client_ip,
    is_ip_allowed,
    parse_allow_cidrs,
)

BRANDING_PATH = pathlib.Path(os.getenv("ANTEX_BRANDING_PATH", "/app/config/branding.json"))
BUDGET_PATH = pathlib.Path(
    os.getenv("ANTEX_BUDGET_PATH", "/app/config/resource-budget-defaults.v1.json")
)
SCHEMAS_DIR = pathlib.Path(os.getenv("ANTEX_SCHEMAS_DIR", "/app/schemas"))
KILL_SWITCH_FILE = pathlib.Path(
    os.getenv("ANTEX_KILL_SWITCH_FILE", "/var/run/antex/kill_switch")
)
AUDIT_PATH = pathlib.Path(os.getenv("ANTEX_AUDIT_PATH", "/data/audit/audit.jsonl"))
ACCESS_LOG_PATH = pathlib.Path(
    os.getenv("ANTEX_ACCESS_LOG_PATH", "/var/log/antex/control-api-access.jsonl")
)
ADMIN_UI_DIR = pathlib.Path(os.getenv("ANTEX_ADMIN_UI_DIR", "/app/admin-ui"))
INTERNAL_TOKEN = os.getenv("ANTEX_INTERNAL_TOKEN", "")
ACTIVE_SCENARIO_PATH = pathlib.Path(
    os.getenv("ANTEX_ACTIVE_SCENARIO_PATH", "/data/scenario/active.json")
)
DEFAULT_TRUSTED_HOSTS = "localhost,127.0.0.1"
MGMT_SESSION_COOKIE = "antex_mgmt_sess"
MGMT_ALLOW_CIDRS = parse_allow_cidrs(
    os.getenv("ANTEX_MGMT_ALLOW_CIDRS", "127.0.0.1/32,::1/128")
)
ADMIN_SESSIONS = AdminSessionStore(
    ttl_seconds=int(os.getenv("ANTEX_MGMT_SESSION_TTL_SECONDS", "900")),
    max_active_sessions=int(os.getenv("ANTEX_MGMT_MAX_ACTIVE_SESSIONS", "32")),
)


def _read_secret(env_var: str, file_env_var: str, default: str = "") -> str:
    file_path = os.getenv(file_env_var)
    if file_path and pathlib.Path(file_path).is_file():
        return pathlib.Path(file_path).read_text(encoding="utf-8").strip()
    return os.getenv(env_var, default).strip()


def _load_json(path: pathlib.Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _trusted_hosts() -> list[str]:
    raw = os.getenv("ANTEX_TRUSTED_HOSTS", DEFAULT_TRUSTED_HOSTS)
    hosts = [h.strip() for h in raw.split(",") if h.strip()]
    return hosts or DEFAULT_TRUSTED_HOSTS.split(",")


def _require_admin_token(x_antex_admin_token: str | None) -> None:
    expected = _read_secret("ANTEX_ADMIN_TOKEN", "ANTEX_ADMIN_TOKEN_FILE")
    if not expected:
        raise HTTPException(status_code=503, detail="Admin authentication not configured")
    if not x_antex_admin_token or not hmac.compare_digest(x_antex_admin_token, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")


def require_admin(x_antex_admin_token: str | None = Header(default=None)) -> None:
    _require_admin_token(x_antex_admin_token)


def _session_binding_secret() -> str:
    return (
        _read_secret("ANTEX_CONFIG_SIGNING_KEY", "ANTEX_CONFIG_SIGNING_KEY_FILE")
        or _read_secret("ANTEX_ADMIN_TOKEN", "ANTEX_ADMIN_TOKEN_FILE")
        or "antex-mgmt-session"
    )


def require_admin_or_session(
    request: Request,
    x_antex_admin_token: str | None = Header(default=None),
    x_antex_csrf_token: str | None = Header(default=None),
) -> None:
    expected = _read_secret("ANTEX_ADMIN_TOKEN", "ANTEX_ADMIN_TOKEN_FILE")
    if not expected:
        raise HTTPException(status_code=503, detail="Admin authentication not configured")
    if x_antex_admin_token and hmac.compare_digest(x_antex_admin_token, expected):
        return
    cookie_sid = request.cookies.get(MGMT_SESSION_COOKIE)
    binding = hash_client_ip(_client_ip(request), _session_binding_secret())
    require_csrf = request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}
    sess = ADMIN_SESSIONS.validate(
        cookie_sid,
        binding,
        require_csrf=require_csrf,
        csrf_token=x_antex_csrf_token,
    )
    if sess is None:
        raise HTTPException(status_code=401, detail="Unauthorized")


class LoginRequest(BaseModel):
    admin_token: str


def _admin_configured() -> bool:
    return bool(_read_secret("ANTEX_ADMIN_TOKEN", "ANTEX_ADMIN_TOKEN_FILE"))


def _client_ip(request: Request) -> str:
    peer = request.client.host if request.client else ""
    if not peer:
        return ""
    return resolve_client_ip(peer, request.headers, MGMT_TRUSTED_PROXIES)


def _classify_access_event(
    *,
    method: str,
    path: str,
    status: int,
    client_ip: str,
    auth_present: bool,
) -> str:
    if status == 400:
        return "mgmt_host_rejected"
    if path == "/readyz" and method == "GET" and status == 200:
        if client_ip not in ("127.0.0.1", "::1"):
            return "mgmt_readyz_probe"
        return "mgmt_healthz"
    if path == "/healthz" and method == "GET" and status == 200:
        return "mgmt_healthz"
    if path.rstrip("/") == "/healthz" and path.endswith("/") and status in (307, 308):
        return "mgmt_suspicious_redirect"
    if path.startswith("/v1/") and status == 401 and not auth_present:
        return "mgmt_unauth_denied"
    if path.startswith("/v1/") and status == 422 and not auth_present:
        return "mgmt_validation_abuse"
    return "mgmt_access"


def _write_access_entry(entry: dict[str, Any]) -> None:
    try:
        ACCESS_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with ACCESS_LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write("antex-access " + json.dumps(entry, separators=(",", ":")) + "\n")
    except OSError:
        pass


app = FastAPI(title="Antex Control API", version="0.4.1", redirect_slashes=False)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=_trusted_hosts())


@app.middleware("http")
async def access_log_middleware(request: Request, call_next):
    client_ip = _client_ip(request)
    if not is_ip_allowed(client_ip, MGMT_ALLOW_CIDRS):
        return JSONResponse(status_code=403, content={"detail": "Management access denied"})
    admin_header = request.headers.get("x-antex-admin-token")
    expected = _read_secret("ANTEX_ADMIN_TOKEN", "ANTEX_ADMIN_TOKEN_FILE") if _admin_configured() else ""
    auth_present = bool(
        (admin_header and expected and hmac.compare_digest(admin_header, expected))
        or request.cookies.get(MGMT_SESSION_COOKIE)
    )
    response = await call_next(request)
    path = request.url.path
    status = response.status_code
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": "control-api",
        "client_ip": client_ip,
        "method": request.method,
        "path": path,
        "query": request.url.query or "",
        "status": status,
        "host": request.headers.get("host", ""),
        "auth_present": auth_present,
        "event_type": _classify_access_event(
            method=request.method,
            path=path,
            status=status,
            client_ip=client_ip,
            auth_present=auth_present,
        ),
    }
    _write_access_entry(entry)
    return response


if ADMIN_UI_DIR.is_dir():
    app.mount("/ui", StaticFiles(directory=str(ADMIN_UI_DIR), html=True), name="ui")


def _audit(action: str, actor: str = "admin") -> None:
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "actor": actor,
        "action": action,
    }
    with AUDIT_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    branding = _load_json(BRANDING_PATH) if BRANDING_PATH.is_file() else {"product_name": "Antex"}
    return {
        "status": "ok",
        "service": "control-api",
        "product": branding.get("product_name", "Antex"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/readyz")
def readyz() -> dict[str, Any]:
    missing = [
        str(p)
        for p in [BRANDING_PATH, BUDGET_PATH, SCHEMAS_DIR / "resource-budget.v1.json"]
        if not p.exists()
    ]
    if missing:
        raise HTTPException(status_code=503, detail={"ready": False, "missing": missing})
    return {"ready": True}


from antex_core.gateway_safety import (
    BoundedRateLimiter,
    parse_trusted_proxies,
    resolve_client_ip,
    resolve_cookie_secure_policy,
)

MGMT_TRUSTED_PROXIES = parse_trusted_proxies(os.getenv("ANTEX_MGMT_TRUSTED_PROXIES", ""))
MGMT_AUTH_RATE_LIMITER = BoundedRateLimiter(
    max_per_minute=max(1, min(int(os.getenv("ANTEX_MGMT_AUTH_RATE_LIMIT_PER_MIN", "10")), 120)),
    max_keys=256,
)
MGMT_COOKIE_SECURE = resolve_cookie_secure_policy(
    os.getenv("ANTEX_DEPLOYMENT_MODE", "tls"),
    os.getenv("ANTEX_MGMT_BIND_IP", "127.0.0.1"),
)

@app.post("/v1/auth/session")
def create_admin_session(body: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
    client_ip = _client_ip(request)
    if not MGMT_AUTH_RATE_LIMITER.allow(client_ip):
        raise HTTPException(status_code=429, detail="Too many authentication attempts")
    _require_admin_token(body.admin_token)
    binding = hash_client_ip(_client_ip(request), _session_binding_secret())
    sess = ADMIN_SESSIONS.create(binding)
    expires_at = (
        datetime.now(timezone.utc) + timedelta(seconds=ADMIN_SESSIONS.ttl_seconds)
    ).isoformat()
    response.set_cookie(
        key=MGMT_SESSION_COOKIE,
        value=sess.session_id,
        httponly=True,
        secure=MGMT_COOKIE_SECURE,
        samesite="strict",
        max_age=ADMIN_SESSIONS.ttl_seconds,
        path="/",
    )
    _audit("mgmt_session_created")
    return {"csrf_token": sess.csrf_token, "expires_at": expires_at}


@app.post("/v1/auth/logout", dependencies=[Depends(require_admin_or_session)])
def logout_admin_session(request: Request, response: Response) -> dict[str, Any]:
    cookie_sid = request.cookies.get(MGMT_SESSION_COOKIE)
    ADMIN_SESSIONS.revoke(cookie_sid)
    response.delete_cookie(key=MGMT_SESSION_COOKIE, path="/")
    _audit("mgmt_session_logout")
    return {"logged_out": True}


@app.get("/v1/config/validate", dependencies=[Depends(require_admin_or_session)])
def validate_config() -> dict[str, Any]:
    schema = _load_json(SCHEMAS_DIR / "resource-budget.v1.json")
    budget = _load_json(BUDGET_PATH)
    validator = Draft202012Validator(schema)
    errors = [e.message for e in validator.iter_errors(budget)]
    if errors:
        raise HTTPException(status_code=422, detail={"valid": False, "errors": errors})
    return {"valid": True, "schema": "resource-budget.v1.json"}


@app.get("/v1/config/export", dependencies=[Depends(require_admin_or_session)])
def export_signed_config() -> dict[str, Any]:
    signing_key = _read_secret("ANTEX_CONFIG_SIGNING_KEY", "ANTEX_CONFIG_SIGNING_KEY_FILE")
    if not signing_key:
        raise HTTPException(status_code=503, detail="Signing key not configured")
    payload = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "branding": _load_json(BRANDING_PATH),
        "resource_budget_defaults": _load_json(BUDGET_PATH),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(signing_key.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    return {"payload": payload, "signature_alg": "HMAC-SHA256", "signature": sig}


@app.get("/v1/kill-switch", dependencies=[Depends(require_admin_or_session)])
def get_kill_switch() -> dict[str, Any]:
    return {"kill_switch_active": KILL_SWITCH_FILE.exists()}


@app.post("/v1/kill-switch", dependencies=[Depends(require_admin_or_session)])
def set_kill_switch(active: bool) -> dict[str, Any]:
    KILL_SWITCH_FILE.parent.mkdir(parents=True, exist_ok=True)
    if active:
        KILL_SWITCH_FILE.write_text(
            datetime.now(timezone.utc).isoformat() + "\n", encoding="utf-8"
        )
    elif KILL_SWITCH_FILE.exists():
        KILL_SWITCH_FILE.unlink()
    _audit(f"kill_switch_active={active}")
    return {"kill_switch_active": KILL_SWITCH_FILE.exists()}


@app.get("/")
def root_ui() -> FileResponse:
    index = ADMIN_UI_DIR / "index.html"
    if index.is_file():
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="UI not mounted")


@app.get("/v1/ops/overview", dependencies=[Depends(require_admin_or_session)])
def ops_overview() -> dict[str, Any]:
    return {
        "product": _load_json(BRANDING_PATH).get("product_name", "Antex"),
        "kill_switch_active": KILL_SWITCH_FILE.exists(),
        "budget_defaults": _load_json(BUDGET_PATH),
    }


@app.get("/v1/ops/scenario", dependencies=[Depends(require_admin_or_session)])
def ops_scenario() -> dict[str, Any]:
    if not ACTIVE_SCENARIO_PATH.is_file():
        raise HTTPException(status_code=503, detail="Active scenario not yet materialized")
    graph = _load_json(ACTIVE_SCENARIO_PATH)
    return {
        "scenario_id": graph["scenario_id"],
        "version": graph["version"],
        "seed": graph["seed"],
        "profile": graph["profile"],
        "entity_count": len(graph.get("entities", [])),
    }


@app.post("/v1/integrations/webhook/test", dependencies=[Depends(require_admin_or_session)])
def webhook_test(url: str) -> dict[str, Any]:
    _audit(f"webhook_test:{url}")
    return {"queued": True, "destination": url, "note": "telemetry profile required for live delivery"}
