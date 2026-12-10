from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Mapping

from antex_core.enterprise_contract import (
    ENTERPRISE_IT_ROUTES,
    InternalEnvResult,
    make_error,
)
from antex_core.generate_enterprise_it import generate_enterprise_it
from antex_core.scenario_query import (
    QueryValidationError,
    apply_list_query,
    parse_list_query,
)
from antex_core.scenario_validate import validate_scenario_graph
from antex_core.session_scenario_state import SessionScenarioState, TicketStateError


def _clean_attrs(attrs: dict[str, Any]) -> dict[str, Any]:
    return {
        k: v
        for k, v in attrs.items()
        if k.lower() not in {"synthetic", "provenance"} and not k.lower().startswith("antex_")
    }


def _doc_slug(entity: dict[str, Any]) -> str:
    uri = str(entity.get("attributes", {}).get("uri", ""))
    if uri.startswith("docs://"):
        rest = uri[len("docs://") :]
        return rest.split("/", 1)[0]
    return str(entity["entity_id"])


class ScenarioCatalog:
    def __init__(self, schemas_dir: Path, active_path: Path, default_seed: int = 42) -> None:
        self._schemas_dir = schemas_dir
        self._active_path = active_path
        self._lock = threading.Lock()
        self._active: dict[str, Any] | None = None
        self._default_seed = default_seed
        self._session_state = SessionScenarioState()
        if self._active_path.is_file():
            self._active = json.loads(self._active_path.read_text(encoding="utf-8"))

    def _schema(self) -> dict[str, Any]:
        return json.loads(
            (self._schemas_dir / "scenario-graph.v1.json").read_text(encoding="utf-8")
        )

    def _set_active(self, graph: dict[str, Any]) -> dict[str, Any]:
        self._active_path.parent.mkdir(parents=True, exist_ok=True)
        self._active_path.write_text(json.dumps(graph, indent=2), encoding="utf-8")
        self._active = graph
        return graph

    def active(self) -> dict[str, Any]:
        with self._lock:
            if self._active is not None:
                return self._active
            seed = self._default_seed
        graph = generate_enterprise_it(seed)
        errors = validate_scenario_graph(graph, self._schema())
        if errors:
            raise ValueError(f"scenario validation failed: {errors}")
        with self._lock:
            if self._active is not None:
                return self._active
            return self._set_active(graph)

    def activate(self, seed: int) -> dict[str, Any]:
        graph = generate_enterprise_it(seed)
        errors = validate_scenario_graph(graph, self._schema())
        if errors:
            raise ValueError(f"scenario validation failed: {errors}")
        with self._lock:
            return self._set_active(graph)

    def _meta(
        self,
        graph: dict[str, Any],
        route_matched: str | None,
        entity_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        return {
            "scenario_id": graph["scenario_id"],
            "seed": graph["seed"],
            "version": graph["version"],
            "route_matched": route_matched,
            "entity_ids": entity_ids or [],
        }

    def _error(
        self,
        graph: dict[str, Any],
        status_code: int,
        code: str,
        message: str,
        template: str | None,
        request_id: str | None,
        headers: dict[str, str] | None = None,
    ) -> InternalEnvResult:
        return InternalEnvResult(
            status_code=status_code,
            body=make_error(code, message, request_id=request_id),
            headers=headers or {},
            internal_meta=self._meta(graph, template),
        )

    def _method_not_allowed(
        self, graph: dict[str, Any], template: str, request_id: str | None
    ) -> InternalEnvResult:
        allowed = ENTERPRISE_IT_ROUTES[template]
        return self._error(
            graph,
            405,
            "method_not_allowed",
            "The HTTP method is not allowed for this resource.",
            template,
            request_id,
            headers={"Allow": ", ".join(allowed)},
        )

    def _not_found(
        self, graph: dict[str, Any], template: str | None, request_id: str | None
    ) -> InternalEnvResult:
        return self._error(
            graph,
            404,
            "not_found",
            "The requested resource could not be found.",
            template,
            request_id,
        )

    def _list_response(
        self,
        graph: dict[str, Any],
        template: str,
        items: list[dict[str, Any]],
        query: Mapping[str, str] | None,
        request_id: str | None,
        *,
        allowed_sort: tuple[str, ...],
        allowed_filters: tuple[str, ...] = (),
    ) -> InternalEnvResult:
        try:
            q = parse_list_query(query, allowed_sort=allowed_sort, allowed_filters=allowed_filters)
        except QueryValidationError as exc:
            return self._error(graph, 400, "bad_request", str(exc), template, request_id)
        body = apply_list_query(items, q)
        return InternalEnvResult(
            status_code=200,
            body=body,
            internal_meta=self._meta(graph, template, [it["id"] for it in body["items"]]),
        )

    def _seed_tickets(self, graph: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            {"id": e["entity_id"], **_clean_attrs(e["attributes"])}
            for e in graph["entities"]
            if e["entity_type"] == "ticket"
        ]

    def resolve_route(
        self,
        method: str,
        route: str,
        request_id: str | None = None,
        *,
        session_id: str | None = None,
        query: Mapping[str, str] | None = None,
        body: dict[str, Any] | None = None,
    ) -> InternalEnvResult:
        graph = self.active()
        verb = method.upper()
        norm = route.rstrip("/") or "/"
        parts = [p for p in norm.split("/") if p]

        # /v1/users
        if norm == "/v1/users":
            if verb not in ENTERPRISE_IT_ROUTES["/v1/users"]:
                return self._method_not_allowed(graph, "/v1/users", request_id)
            users = [
                {"id": u["entity_id"], **_clean_attrs(u["attributes"])}
                for u in graph["entities"]
                if u["entity_type"] == "user"
            ]
            return self._list_response(
                graph,
                "/v1/users",
                users,
                query,
                request_id,
                allowed_sort=("id", "display_name", "role"),
                allowed_filters=("department_id", "role", "status"),
            )

        # /v1/users/{id}
        if len(parts) == 3 and parts[0] == "v1" and parts[1] == "users":
            if verb not in ENTERPRISE_IT_ROUTES["/v1/users/{id}"]:
                return self._method_not_allowed(graph, "/v1/users/{id}", request_id)
            target_id = parts[2]
            user = next(
                (
                    e
                    for e in graph["entities"]
                    if e["entity_type"] == "user" and e["entity_id"] == target_id
                ),
                None,
            )
            if user is None:
                return self._not_found(graph, "/v1/users/{id}", request_id)
            return InternalEnvResult(
                status_code=200,
                body={"id": user["entity_id"], **_clean_attrs(user["attributes"])},
                internal_meta=self._meta(graph, "/v1/users/{id}", [user["entity_id"]]),
            )

        # /v1/departments
        if norm == "/v1/departments":
            if verb not in ENTERPRISE_IT_ROUTES["/v1/departments"]:
                return self._method_not_allowed(graph, "/v1/departments", request_id)
            depts = [
                {"id": d["entity_id"], **_clean_attrs(d["attributes"])}
                for d in graph["entities"]
                if d["entity_type"] == "department"
            ]
            return self._list_response(
                graph, "/v1/departments", depts, query, request_id, allowed_sort=("id", "name")
            )

        # /v1/services
        if norm == "/v1/services":
            if verb not in ENTERPRISE_IT_ROUTES["/v1/services"]:
                return self._method_not_allowed(graph, "/v1/services", request_id)
            services = [
                {"id": s["entity_id"], **_clean_attrs(s["attributes"])}
                for s in graph["entities"]
                if s["entity_type"] == "service"
            ]
            return self._list_response(
                graph,
                "/v1/services",
                services,
                query,
                request_id,
                allowed_sort=("id", "name"),
                allowed_filters=("owner_department_id", "status"),
            )

        # /v1/services/{id}
        if len(parts) == 3 and parts[0] == "v1" and parts[1] == "services":
            if verb not in ENTERPRISE_IT_ROUTES["/v1/services/{id}"]:
                return self._method_not_allowed(graph, "/v1/services/{id}", request_id)
            target_id = parts[2]
            svc = next(
                (
                    e
                    for e in graph["entities"]
                    if e["entity_type"] == "service" and e["entity_id"] == target_id
                ),
                None,
            )
            if svc is None:
                return self._not_found(graph, "/v1/services/{id}", request_id)
            return InternalEnvResult(
                status_code=200,
                body={"id": svc["entity_id"], **_clean_attrs(svc["attributes"])},
                internal_meta=self._meta(graph, "/v1/services/{id}", [svc["entity_id"]]),
            )

        # /v1/assets/hosts
        if norm == "/v1/assets/hosts":
            if verb not in ENTERPRISE_IT_ROUTES["/v1/assets/hosts"]:
                return self._method_not_allowed(graph, "/v1/assets/hosts", request_id)
            hosts = [
                {"id": h["entity_id"], **_clean_attrs(h["attributes"])}
                for h in graph["entities"]
                if h["entity_type"] == "host"
            ]
            return self._list_response(
                graph,
                "/v1/assets/hosts",
                hosts,
                query,
                request_id,
                allowed_sort=("id", "hostname"),
                allowed_filters=("zone", "owner_department_id"),
            )

        # /v1/docs
        if norm == "/v1/docs":
            if verb not in ENTERPRISE_IT_ROUTES["/v1/docs"]:
                return self._method_not_allowed(graph, "/v1/docs", request_id)
            docs = [
                {"id": d["entity_id"], "slug": _doc_slug(d), **_clean_attrs(d["attributes"])}
                for d in graph["entities"]
                if d["entity_type"] == "document"
            ]
            return self._list_response(
                graph, "/v1/docs", docs, query, request_id, allowed_sort=("id", "slug", "title")
            )

        # /v1/docs/{slug}
        if len(parts) == 3 and parts[0] == "v1" and parts[1] == "docs":
            if verb not in ENTERPRISE_IT_ROUTES["/v1/docs/{slug}"]:
                return self._method_not_allowed(graph, "/v1/docs/{slug}", request_id)
            slug = parts[2]
            doc = next(
                (
                    e
                    for e in graph["entities"]
                    if e["entity_type"] == "document"
                    and (_doc_slug(e) == slug or e["entity_id"] == slug)
                ),
                None,
            )
            if doc is None:
                return self._not_found(graph, "/v1/docs/{slug}", request_id)
            return InternalEnvResult(
                status_code=200,
                body={
                    "id": doc["entity_id"],
                    "slug": _doc_slug(doc),
                    **_clean_attrs(doc["attributes"]),
                },
                internal_meta=self._meta(graph, "/v1/docs/{slug}", [doc["entity_id"]]),
            )

        # /v1/tickets
        if norm == "/v1/tickets":
            if verb not in ENTERPRISE_IT_ROUTES["/v1/tickets"]:
                return self._method_not_allowed(graph, "/v1/tickets", request_id)
            seed_tickets = self._seed_tickets(graph)
            if verb == "GET":
                all_tickets = self._session_state.list_tickets(session_id, seed_tickets)
                return self._list_response(
                    graph,
                    "/v1/tickets",
                    all_tickets,
                    query,
                    request_id,
                    allowed_sort=("id", "status", "priority"),
                    allowed_filters=("status", "priority"),
                )
            # POST /v1/tickets
            sid_key = session_id or "default"
            user_ids = {e["entity_id"] for e in graph["entities"] if e["entity_type"] == "user"}
            svc_ids = {e["entity_id"] for e in graph["entities"] if e["entity_type"] == "service"}
            try:
                created = self._session_state.create_ticket(
                    session_id=sid_key,
                    seed=int(graph["seed"]),
                    body=body,
                    valid_user_ids=user_ids,
                    valid_service_ids=svc_ids,
                )
            except TicketStateError as exc:
                return self._error(
                    graph, exc.status_code, exc.code, exc.message, "/v1/tickets", request_id
                )
            return InternalEnvResult(
                status_code=201,
                body=created,
                internal_meta=self._meta(graph, "/v1/tickets", [created["id"]]),
            )

        # /v1/tickets/{id}
        if len(parts) == 3 and parts[0] == "v1" and parts[1] == "tickets":
            if verb not in ENTERPRISE_IT_ROUTES["/v1/tickets/{id}"]:
                return self._method_not_allowed(graph, "/v1/tickets/{id}", request_id)
            ticket_id = parts[2]
            seed_tickets = self._seed_tickets(graph)
            if verb == "GET":
                ticket = self._session_state.get_ticket(session_id, ticket_id, seed_tickets)
                if ticket is None:
                    return self._not_found(graph, "/v1/tickets/{id}", request_id)
                return InternalEnvResult(
                    status_code=200,
                    body=ticket,
                    internal_meta=self._meta(graph, "/v1/tickets/{id}", [ticket["id"]]),
                )
            # PATCH /v1/tickets/{id}
            sid_key = session_id or "default"
            try:
                updated = self._session_state.patch_ticket(
                    session_id=sid_key,
                    ticket_id=ticket_id,
                    body=body,
                    seed_ticket_ids={t["id"] for t in seed_tickets},
                    seed_tickets=seed_tickets,
                )
            except TicketStateError as exc:
                return self._error(
                    graph, exc.status_code, exc.code, exc.message, "/v1/tickets/{id}", request_id
                )
            return InternalEnvResult(
                status_code=200,
                body=updated,
                internal_meta=self._meta(graph, "/v1/tickets/{id}", [updated["id"]]),
            )

        return self._not_found(graph, None, request_id)
