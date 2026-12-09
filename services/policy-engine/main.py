import os
import pathlib
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from antex_core.policy_engine import PolicyEngine

POLICIES_PATH = pathlib.Path(
    os.getenv("ANTEX_POLICIES_PATH", "/app/config/engagement-policies.v1.json")
)
INTERNAL_TOKEN = os.getenv("ANTEX_INTERNAL_TOKEN", "")
engine = PolicyEngine(POLICIES_PATH)
app = FastAPI(title="Antex Policy Engine", version="0.3.0")


def _auth(token: str | None) -> None:
    if not INTERNAL_TOKEN or token != INTERNAL_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")


class DecideRequest(BaseModel):
    session_id: str
    risk_score: int


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "policy-engine"}


@app.post("/v1/decide")
def decide(
    req: DecideRequest,
    x_antex_internal_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _auth(x_antex_internal_token)
    decision = engine.decide(req.risk_score)
    decision["session_id"] = req.session_id
    return decision


@app.post("/v1/simulate")
def simulate(
    risk_score: int,
    x_antex_internal_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _auth(x_antex_internal_token)
    return engine.decide(risk_score)