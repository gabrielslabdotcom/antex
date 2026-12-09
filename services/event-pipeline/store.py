from __future__ import annotations

import json
import pathlib
import threading
from typing import Any

from antex_core.integrity import compute_event_hash


class AppendEventStore:
    """Append-only JSONL event store with hash chaining."""

    def __init__(self, path: pathlib.Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if not self.path.exists():
            self.path.touch()

    def _last_hash(self) -> str:
        if self.path.stat().st_size == 0:
            return ""
        last_line = ""
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                last_line = line
        if not last_line:
            return ""
        record = json.loads(last_line)
        return str(record.get("event_hash", ""))

    def append(self, event: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            previous = self._last_hash()
            event_hash = compute_event_hash(event, previous)
            record = {**event, "previous_event_hash": previous, "event_hash": event_hash}
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, sort_keys=True) + "\n")
            return record

    def verify(self) -> tuple[bool, list[str]]:
        errors: list[str] = []
        previous = ""
        with self.path.open("r", encoding="utf-8") as fh:
            for i, line in enumerate(fh, start=1):
                record = json.loads(line)
                if record.get("previous_event_hash", "") != previous:
                    errors.append(f"line {i}: previous_event_hash mismatch")
                core = {
                    k: v
                    for k, v in record.items()
                    if k not in {"event_hash", "previous_event_hash"}
                }
                expected = compute_event_hash(core, previous)
                if record.get("event_hash") != expected:
                    errors.append(f"line {i}: event_hash mismatch")
                previous = str(record.get("event_hash", ""))
        return len(errors) == 0, errors