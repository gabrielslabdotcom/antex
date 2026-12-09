import os
import pathlib
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from antex_core.behavior_engine import BehaviorEngine

RULES_PATH = pathlib.Path(os.getenv("ANTEX_RULES_PATH", "/app/config/threat-scoring-rules.v1.json"))
INTERNAL_TOKEN = os.getenv("ANTEX_INTERNAL_TOKEN", "")
engine = BehaviorEngine(RULES_PATH)
app = FastAPI(title="Antex Behavior Engine", version="0.3.0")


def _auth(token: str | None) -> None:
    if not INTERNAL_TOKEN or token != INTERNAL_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")


class ScoreRequest(BaseModel):
    session_id: str
    features: dict[str, float] = Field(default_factory=dict)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "behavior-engine"}


@app.post("/v1/score")
def score(
    req: ScoreRequest,
    x_antex_internal_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _auth(x_antex_internal_token)
    result = engine.score(req.features)
    result["session_id"] = req.session_id
    return result