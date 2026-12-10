import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.session_scenario_state import SessionScenarioState, TicketStateError  # noqa: E402


class TestSessionScenarioState(unittest.TestCase):
    def test_create_patch_and_session_isolation(self) -> None:
        state = SessionScenarioState(max_sessions=10, max_tickets_per_session=2)
        seed_tickets = [{"id": "ticket-1001-42", "title": "Seed", "status": "open", "priority": "high"}]

        t1 = state.create_ticket(
            session_id="sess-a",
            seed=42,
            body={"title": "Fix DNS", "priority": "normal", "requester_id": "user-alice-42"},
            valid_user_ids={"user-alice-42"},
            valid_service_ids={"svc-inventory-42"},
        )
        self.assertEqual(t1["id"], "ticket-s42-001")

        # Isolated from sess-b
        self.assertEqual(len(state.list_tickets("sess-a", seed_tickets)), 2)
        self.assertEqual(len(state.list_tickets("sess-b", seed_tickets)), 1)

        # Patch created ticket in sess-a
        patched = state.patch_ticket(
            session_id="sess-a",
            ticket_id=t1["id"],
            body={"status": "closed"},
            seed_ticket_ids={"ticket-1001-42"},
            seed_tickets=seed_tickets,
        )
        self.assertEqual(patched["status"], "closed")

        # Cap enforced
        state.create_ticket(
            session_id="sess-a",
            seed=42,
            body={"title": "Second", "priority": "low", "requester_id": "user-alice-42"},
            valid_user_ids={"user-alice-42"},
            valid_service_ids=set(),
        )
        with self.assertRaises(TicketStateError) as ctx:
            state.create_ticket(
                session_id="sess-a",
                seed=42,
                body={"title": "Third", "priority": "low", "requester_id": "user-alice-42"},
                valid_user_ids={"user-alice-42"},
                valid_service_ids=set(),
            )
        self.assertEqual(ctx.exception.status_code, 429)


if __name__ == "__main__":
    unittest.main()
