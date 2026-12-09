from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SECRET_PATTERNS = [
    re.compile(r"(?i)authorization:\s*bearer\s+\S+"),
    re.compile(r"(?i)authorization:\s*basic\s+\S+"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"ghp_[A-Za-z0-9]{36}"),
]


def redact_text(value: str) -> str:
    redacted = value
    for pattern in SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def redact_mapping(data: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, val in data.items():
        lower = key.lower()
        if lower in {"authorization", "password", "secret", "token", "api_key"}:
            clean[key] = "[REDACTED]"
        elif isinstance(val, str):
            clean[key] = redact_text(val)
        elif isinstance(val, dict):
            clean[key] = redact_mapping(val)
        else:
            clean[key] = val
    return clean