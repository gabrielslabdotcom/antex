import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))
sys.path.insert(0, str(ROOT / "services" / "event-pipeline"))

from antex_core.integrity import compute_event_hash  # noqa: E402
from antex_core.redaction import redact_text  # noqa: E402
from store import AppendEventStore  # noqa: E402


class TestIntegrityAndRedaction(unittest.TestCase):
    def test_hash_chain_links(self) -> None:
        e1 = {"schema_version": "1.0", "event_id": "a", "event_type": "session.started"}
        h1 = compute_event_hash(e1, "")
        e2 = {"schema_version": "1.0", "event_id": "b", "event_type": "request.received"}
        h2 = compute_event_hash(e2, h1)
        self.assertNotEqual(h1, h2)

    def test_redact_authorization_header(self) -> None:
        raw = "Authorization: Bearer super-secret-token"
        self.assertIn("[REDACTED]", redact_text(raw))

    def test_append_store_verifies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = AppendEventStore(pathlib.Path(tmp) / "events.jsonl")
            base = {
                "schema_version": "1.0",
                "timestamp": "2026-12-09T00:00:00Z",
                "session_id": "sess-1",
                "correlation_id": "corr-1",
            }
            store.append({**base, "event_id": "1", "event_type": "session.started"})
            store.append({**base, "event_id": "2", "event_type": "request.received"})
            ok, errors = store.verify()
            self.assertTrue(ok, errors)


if __name__ == "__main__":
    unittest.main()