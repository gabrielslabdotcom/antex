#!/usr/bin/env python3
"""Scenario authoring CLI (Phase 3)."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.generate_enterprise_it import generate_enterprise_it  # noqa: E402
from antex_core.scenario_validate import validate_scenario_graph  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Antex scenario CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_val = sub.add_parser("validate")
    p_val.add_argument("--seed", type=int, default=42)
    p_prev = sub.add_parser("preview")
    p_prev.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    graph = generate_enterprise_it(args.seed)
    schema = json.loads((ROOT / "schemas" / "scenario-graph.v1.json").read_text(encoding="utf-8"))
    errors = validate_scenario_graph(graph, schema)
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, indent=2))
        sys.exit(1)
    if args.cmd == "preview":
        print(
            json.dumps(
                {
                    "scenario_id": graph["scenario_id"],
                    "entity_count": len(graph["entities"]),
                    "relationship_count": len(graph["relationships"]),
                },
                indent=2,
            )
        )
    else:
        print(json.dumps({"valid": True, "scenario_id": graph["scenario_id"]}, indent=2))


if __name__ == "__main__":
    main()