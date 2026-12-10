import json
import os
import pathlib
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from jsonschema import Draft202012Validator

from store import AppendEventStore

SCHEMAS_DIR = pathlib.Path(os.getenv("ANTEX_SCHEMAS_DIR", "/app/schemas"))
EVENT_PATH = pathlib.Path(os.getenv("ANTEX_EVENT_STORE_PATH", "/data/events/events.jsonl"))
INTERNAL_TOKEN = os.getenv("ANTEX_INTERNAL_TOKEN", "")

store = AppendEventStore(EVENT_PATH)
event_schema = json.loads((SCHEMAS_DIR / "deception-event.v1.json").read_text(encoding="utf-8"))
validator = Draft202012Validator(event_schema)

app = FastAPI(title="Antex Event Pipeline", version="0.4.1")


def _auth_internal(token: str | None) -> None:
    if not INTERNAL_TOKEN:
        raise HTTPException(status_code=503, detail="Internal auth not configured")
    if not token or token != INTERNAL_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "event-pipeline"}


@app.get("/readyz")
def readyz() -> dict[str, bool]:
    return {"ready": SCHEMAS_DIR.is_dir() and EVENT_PATH.parent.exists()}


@app.post("/v1/events")
def ingest_event(
    event: dict[str, Any],
    x_antex_internal_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _auth_internal(x_antex_internal_token)
    errors = [e.message for e in validator.iter_errors(event)]
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})
    stored = store.append(event)
    return {"accepted": True, "event_id": stored["event_id"], "event_hash": stored["event_hash"]}


@app.get("/v1/integrity/verify")
def verify_integrity(
    x_antex_internal_token: str | None = Header(default=None),
) -> dict[str, Any]:
    _auth_internal(x_antex_internal_token)
    ok, errors = store.verify()
    return {
        "verified": ok,
        "errors": errors,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "integrity_event_id": str(uuid.uuid4()),
    }