#!/usr/bin/env python3
"""Fail-closed secret pattern scanner for Antex CI.

Replaces the external ripgrep dependency so missing binaries can never be
misinterpreted as a clean scan.
"""
from __future__ import annotations

import os
import pathlib
import re
import sys

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("private_key", re.compile(r"-----BEGIN (?:RSA|EC|OPENSSH) PRIVATE KEY-----")),
    ("github_pat", re.compile(r"ghp_[A-Za-z0-9]{36}")),
    ("github_fine_grained_pat", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("openai_api_key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("anthropic_api_key", re.compile(r"sk-ant-[A-Za-z0-9\-_]{20,}")),
    ("generic_bearer_token", re.compile(r"(?i)bearer\s+[A-Za-z0-9\-_\.]{20,}")),
]

SKIP_DIRS = {
    ".git",
    "__pycache__",
    "agent_deception_appliance_workbook",
    ".venv",
    ".venv-v042",
    "venv",
    "node_modules",
    "antex-v042-cursor-package",
    "antex_v041_cursor_package",
    "antex_v04_cursor_package",
}

SKIP_SUFFIXES = {".zip", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".pyc", ".pdf"}


def scan_directory(root: pathlib.Path) -> list[tuple[str, int, str]]:
    """Return list of (rel_path, line_no, pattern_name) matches.

    Raises FileNotFoundError if root does not exist (fail-closed).
    """
    if not root.exists():
        raise FileNotFoundError(f"Scan root does not exist: {root}")
    findings: list[tuple[str, int, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fname in sorted(filenames):
            fpath = pathlib.Path(dirpath) / fname
            if fpath.suffix.lower() in SKIP_SUFFIXES:
                continue
            try:
                raw = fpath.read_bytes()
            except OSError as exc:
                raise RuntimeError(f"Failed to read {fpath}: {exc}") from exc
            if b"\x00" in raw[:8192]:
                continue
            text = raw.decode("utf-8", errors="replace")
            rel = str(fpath.relative_to(root))
            for lineno, line in enumerate(text.splitlines(), start=1):
                for name, pat in SECRET_PATTERNS:
                    if pat.search(line):
                        findings.append((rel, lineno, name))
    return findings


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    target = pathlib.Path(args[0]) if args else pathlib.Path(".")
    try:
        hits = scan_directory(target)
    except Exception as exc:
        print(f"[secret-scan] ERROR (fail-closed): {exc}", file=sys.stderr)
        return 2
    if hits:
        for rel, lineno, name in hits:
            print(f"[secret-scan] MATCH ({name}): {rel}:{lineno}", file=sys.stderr)
        return 1
    print("[secret-scan] Clean.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
