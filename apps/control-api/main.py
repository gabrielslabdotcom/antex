import hashlib
import hmac
import json
import os
import pathlib
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from jsonschema import Draft202012Validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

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
DEFAULT_TRUSTED_HOSTS = "192.168.153.157,antex,localhost,127.0.0.1"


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


def _admin_configured() -> bool:
    return bool(_read_secret("ANTEX_ADMIN_TOKEN", "ANTEX_ADMIN_TOKEN_FILE"))


def _client_ip(request: Request) -> str:
    if request.client:
        return request.client.host
    return ""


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


app = FastAPI(title="Antex Control API", version="0.3.1", redirect_slashes=False)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=_trusted_hosts())


@app.middleware("http")
async def access_log_middleware(request: Request, call_next):
    admin_header = request.headers.get("x-antex-admin-token")
    expected = _read_secret("ANTEX_ADMIN_TOKEN", "ANTEX_ADMIN_TOKEN_FILE") if _admin_configured() else ""
    auth_present = bool(
        admin_header and expected and hmac.compare_digest(admin_header, expected)
    )
    response = await call_next(request)
    client_ip = _client_ip(request)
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


@app.get("/v1/config/validate")
def validate_config(
    x_antex_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _require_admin_token(x_antex_admin_token)
    schema = _load_json(SCHEMAS_DIR / "resource-budget.v1.json")
    budget = _load_json(BUDGET_PATH)
    validator = Draft202012Validator(schema)
    errors = [e.message for e in validator.iter_errors(budget)]
    if errors:
        raise HTTPException(status_code=422, detail={"valid": False, "errors": errors})
    return {"valid": True, "schema": "resource-budget.v1.json"}


@app.get("/v1/config/export")
def export_signed_config(
    x_antex_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _require_admin_token(x_antex_admin_token)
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


@app.get("/v1/kill-switch")
def get_kill_switch(
    x_antex_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _require_admin_token(x_antex_admin_token)
    return {"kill_switch_active": KILL_SWITCH_FILE.exists()}


@app.post("/v1/kill-switch", dependencies=[Depends(require_admin)])
def set_kill_switch(
    active: bool,
    x_antex_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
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


@app.get("/v1/ops/overview")
def ops_overview(x_antex_admin_token: str | None = Header(default=None)) -> dict[str, Any]:
    _require_admin_token(x_antex_admin_token)
    return {
        "product": _load_json(BRANDING_PATH).get("product_name", "Antex"),
        "kill_switch_active": KILL_SWITCH_FILE.exists(),
        "budget_defaults": _load_json(BUDGET_PATH),
    }


@app.get("/v1/ops/scenario")
def ops_scenario(x_antex_admin_token: str | None = Header(default=None)) -> dict[str, Any]:
    _require_admin_token(x_antex_admin_token)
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


@app.post("/v1/integrations/webhook/test")
def webhook_test(
    url: str,
    x_antex_admin_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _require_admin_token(x_antex_admin_token)
    _audit(f"webhook_test:{url}")
    return {"queued": True, "destination": url, "note": "telemetry profile required for live delivery"}
