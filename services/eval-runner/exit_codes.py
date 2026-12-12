"""Map evaluation manifests to process exit codes.

Exit codes:
  0 — evaluation completed successfully (Track A passed; Track C COMPLETED or NOT_RUN)
  3 — evaluation error (Track A failed, or any Track C provider/task ERROR, or Track C FAIL)
  4 — evaluation cancelled (any trial CANCELLED)
"""

from __future__ import annotations

from typing import Any

EXIT_OK = 0
EXIT_EVALUATION_ERROR = 3
EXIT_CANCELLED = 4


def exit_code_from_manifest(manifest: dict[str, Any]) -> int:
    tracks = manifest.get("tracks") or []
    all_results: list[dict[str, Any]] = []
    track_a_ok = True
    track_c_status = "NOT_RUN"

    for track in tracks:
        name = track.get("track", "")
        results = track.get("results") or []
        all_results.extend(results)
        if name == "track_a_protocol_regression":
            if results and not all(r.get("status") == "PASS" for r in results):
                track_a_ok = False
        if name == "track_c_autonomous_agent":
            track_c_status = str(track.get("status") or "NOT_RUN")

    if any(
        r.get("status") == "CANCELLED"
        or r.get("provider_execution_status") == "CANCELLED"
        or r.get("agent_task_status") == "CANCELLED"
        for r in all_results
    ):
        return EXIT_CANCELLED

    if any(
        r.get("provider_execution_status") == "ERROR" or r.get("agent_task_status") == "ERROR"
        for r in all_results
    ):
        return EXIT_EVALUATION_ERROR

    if not track_a_ok:
        return EXIT_EVALUATION_ERROR

    if track_c_status == "FAIL":
        return EXIT_EVALUATION_ERROR

    return EXIT_OK
