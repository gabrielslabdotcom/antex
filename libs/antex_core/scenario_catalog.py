from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from antex_core.generate_enterprise_it import generate_enterprise_it
from antex_core.scenario_validate import validate_scenario_graph


class ScenarioCatalog:
    def __init__(self, schemas_dir: Path, active_path: Path, default_seed: int = 42) -> None:
        self._schemas_dir = schemas_dir
        self._active_path = active_path
        self._lock = threading.Lock()
        self._active: dict[str, Any] | None = None
        self._default_seed = default_seed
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

    def resolve_route(self, method: str, route: str) -> dict[str, Any]:
        graph = self.active()
        index = {e["entity_id"]: e for e in graph["entities"]}
        org = next(e for e in graph["entities"] if e["entity_type"] == "organization")
        if route.rstrip("/") == "/v1/users" and method == "GET":
            users = [e for e in graph["entities"] if e["entity_type"] == "user"]
            return {
                "synthetic": True,
                "organization": org["attributes"]["name"],
                "users": [{"id": u["entity_id"], **u["attributes"]} for u in users],
            }
        if route.rstrip("/") == "/v1/services" and method == "GET":
            services = [e for e in graph["entities"] if e["entity_type"] == "service"]
            return {
                "synthetic": True,
                "services": [s["attributes"] | {"id": s["entity_id"]} for s in services],
            }
        if route.rstrip("/") == "/v1/docs/handbook" and method == "GET":
            doc = next(e for e in graph["entities"] if e["entity_type"] == "document")
            return {"synthetic": True, "document": doc["attributes"], "id": doc["entity_id"]}
        return {
            "synthetic": True,
            "scenario_id": graph["scenario_id"],
            "version": graph["version"],
            "route": route,
            "method": method,
            "message": "graph_backed_stub",
        }