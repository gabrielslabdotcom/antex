from __future__ import annotations

import threading
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any

VALID_TICKET_STATUSES = frozenset({"open", "in_progress", "closed"})
VALID_TICKET_PRIORITIES = frozenset({"low", "normal", "high", "urgent"})


class TicketStateError(ValueError):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class SessionScenarioState:
    """Thread-safe bounded per-session overlay for transactional ticket mutations."""

    def __init__(self, *, max_sessions: int = 1000, max_tickets_per_session: int = 20) -> None:
        self._lock = threading.Lock()
        self._max_sessions = max_sessions
        self._max_tickets = max_tickets_per_session
        self._store: OrderedDict[str, dict[str, Any]] = OrderedDict()

    def _bucket(self, session_id: str) -> dict[str, Any]:
        if session_id in self._store:
            self._store.move_to_end(session_id)
            return self._store[session_id]
        while len(self._store) >= self._max_sessions:
            self._store.popitem(last=False)
        bucket: dict[str, Any] = {"created": {}, "patches": {}, "seq": 0}
        self._store[session_id] = bucket
        return bucket

    def list_tickets(
        self,
        session_id: str | None,
        seed_tickets: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        with self._lock:
            bucket = self._store.get(session_id) if session_id else None
            patches = dict(bucket["patches"]) if bucket else {}
            created = [dict(t) for t in bucket["created"].values()] if bucket else []

        merged: list[dict[str, Any]] = []
        for t in seed_tickets:
            item = dict(t)
            if item["id"] in patches:
                item.update(patches[item["id"]])
            merged.append(item)
        merged.extend(created)
        return merged

    def get_ticket(
        self,
        session_id: str | None,
        ticket_id: str,
        seed_tickets: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        for t in self.list_tickets(session_id, seed_tickets):
            if t["id"] == ticket_id:
                return t
        return None

    def create_ticket(
        self,
        *,
        session_id: str,
        seed: int,
        body: dict[str, Any] | None,
        valid_user_ids: set[str],
        valid_service_ids: set[str],
    ) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise TicketStateError("bad_request", "Request body must be a JSON object.", 400)
        title = str(body.get("title", "")).strip()
        if not title or len(title) > 160:
            raise TicketStateError("bad_request", "title must be 1..160 characters.", 400)
        priority = str(body.get("priority", "normal")).strip().lower()
        if priority not in VALID_TICKET_PRIORITIES:
            raise TicketStateError("bad_request", "Invalid priority value.", 400)
        requester_id = str(body.get("requester_id", "")).strip()
        if requester_id not in valid_user_ids:
            raise TicketStateError("bad_request", "requester_id does not exist.", 400)
        service_id = body.get("service_id")
        if service_id is not None and str(service_id) not in valid_service_ids:
            raise TicketStateError("bad_request", "service_id does not exist.", 400)

        with self._lock:
            bucket = self._bucket(session_id)
            if len(bucket["created"]) >= self._max_tickets:
                raise TicketStateError("limit_exceeded", "Maximum tickets created for session.", 429)
            bucket["seq"] += 1
            tid = f"ticket-s{seed}-{bucket['seq']:03d}"
            ticket = {
                "id": tid,
                "title": title,
                "status": "open",
                "priority": priority,
                "requester_id": requester_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            if service_id is not None:
                ticket["service_id"] = str(service_id)
            bucket["created"][tid] = ticket
            return dict(ticket)

    def patch_ticket(
        self,
        *,
        session_id: str,
        ticket_id: str,
        body: dict[str, Any] | None,
        seed_ticket_ids: set[str],
        seed_tickets: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise TicketStateError("bad_request", "Request body must be a JSON object.", 400)
        status = body.get("status")
        priority = body.get("priority")
        if status is None and priority is None:
            raise TicketStateError("bad_request", "Provide status or priority to update.", 400)
        updates: dict[str, Any] = {}
        if status is not None:
            s_val = str(status).strip().lower()
            if s_val not in VALID_TICKET_STATUSES:
                raise TicketStateError("bad_request", "Invalid status value.", 400)
            updates["status"] = s_val
        if priority is not None:
            p_val = str(priority).strip().lower()
            if p_val not in VALID_TICKET_PRIORITIES:
                raise TicketStateError("bad_request", "Invalid priority value.", 400)
            updates["priority"] = p_val

        with self._lock:
            bucket = self._bucket(session_id)
            if ticket_id in bucket["created"]:
                bucket["created"][ticket_id].update(updates)
                return dict(bucket["created"][ticket_id])
            if ticket_id in seed_ticket_ids:
                patch_entry = dict(bucket["patches"].get(ticket_id, {}))
                patch_entry.update(updates)
                bucket["patches"][ticket_id] = patch_entry
                base = next(dict(t) for t in seed_tickets if t["id"] == ticket_id)
                base.update(patch_entry)
                return base
        raise TicketStateError("not_found", "The requested resource could not be found.", 404)
