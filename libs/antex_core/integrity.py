from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_event_bytes(event: dict[str, Any]) -> bytes:
    return json.dumps(event, sort_keys=True, separators=(",", ":")).encode("utf-8")


def compute_event_hash(event: dict[str, Any], previous_event_hash: str = "") -> str:
    payload = dict(event)
    payload["previous_event_hash"] = previous_event_hash
    return hashlib.sha256(canonical_event_bytes(payload)).hexdigest()