import dataclasses
import os
import pathlib
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from antex_core.scenario_catalog import ScenarioCatalog

SCHEMAS_DIR = pathlib.Path(os.getenv("ANTEX_SCHEMAS_DIR", "/app/schemas"))
ACTIVE_PATH = pathlib.Path(os.getenv("ANTEX_ACTIVE_SCENARIO_PATH", "/data/scenario/active.json"))
DEFAULT_SEED = int(os.getenv("ANTEX_SCENARIO_SEED", "42"))
INTERNAL_TOKEN = os.getenv("ANTEX_INTERNAL_TOKEN", "")

catalog = ScenarioCatalog(SCHEMAS_DIR, ACTIVE_PATH, DEFAULT_SEED)
app = FastAPI(title="Antex Environment Engine", version="0.3.0")


def _auth(token: str | None) -> None:
    if not INTERNAL_TOKEN or token != INTERNAL_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")


class HandleRequest(BaseModel):
    method: str
    route: str
    body: dict[str, Any] | None = None
    session_id: str | None = None
    query: dict[str, str] | None = None


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "environment-engine"}


@app.get("/v1/scenario/active")
def get_active() -> dict[str, Any]:
    g = catalog.active()
    return {
        "scenario_id": g["scenario_id"],
        "version": g["version"],
        "seed": g["seed"],
        "profile": g["profile"],
        "entity_count": len(g["entities"]),
    }


@app.post("/v1/scenario/activate")
def activate(seed: int, x_antex_internal_token: str | None = Header(default=None)) -> dict[str, Any]:
    _auth(x_antex_internal_token)
    g = catalog.activate(seed)
    return {"activated": True, "scenario_id": g["scenario_id"], "version": g["version"]}


@app.post("/v1/handle")
def handle(
    req: HandleRequest,
    x_antex_internal_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _auth(x_antex_internal_token)
    result = catalog.resolve_route(
        req.method.upper(),
        req.route,
        session_id=req.session_id,
        query=req.query,
        body=req.body,
    )
    return dataclasses.asdict(result)