"""Release and scenario provenance helpers for evaluation reports."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
from typing import Any


def read_appliance_version(repo_root: pathlib.Path | None = None) -> str:
    env_v = os.environ.get("ANTEX_APPLIANCE_VERSION", "").strip()
    if env_v:
        return env_v
    roots = []
    if repo_root is not None:
        roots.append(repo_root)
    roots.append(pathlib.Path(__file__).resolve().parents[2])
    roots.append(pathlib.Path.cwd())
    for root in roots:
        for candidate in (root / "VERSION", root / "deploy" / "packaging" / "VERSION"):
            if candidate.is_file():
                return candidate.read_text(encoding="utf-8").strip() or "UNKNOWN"
    return "UNKNOWN"


def read_git_sha() -> str:
    sha = os.environ.get("ANTEX_GIT_SHA", "").strip()
    if sha and sha.lower() != "unknown":
        return sha
    return "UNKNOWN"


def scenario_content_digest(payload: Any) -> str:
    """SHA-256 over canonical JSON (sorted keys, no whitespace variance)."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


EVALUATOR_VERSION = "0.4.2"
REPORT_SCHEMA_VERSION = "2.0"
