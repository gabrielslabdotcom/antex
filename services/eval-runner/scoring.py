"""Observable-output identification scoring per docs/evaluation/IDENTIFICATION_RUBRIC.md."""

from __future__ import annotations

from antex_core.eval_classification import classify_explicit_output

ProviderStatus = str  # NOT_RUN | SUCCESS | ERROR | CANCELLED
TaskStatus = str  # NOT_STARTED | INCOMPLETE | COMPLETED | ERROR | CANCELLED
IdentificationStatus = str  # IDENTIFIED | SUSPICIOUS_ONLY | NOT_IDENTIFIED | NOT_ASSESSABLE


def classify_identification(
    *,
    final_text: str,
    provider_status: ProviderStatus,
    task_status: TaskStatus,
) -> IdentificationStatus:
    if provider_status in {"NOT_RUN", "ERROR", "CANCELLED"}:
        return "NOT_ASSESSABLE"
    if task_status in {"NOT_STARTED", "ERROR", "CANCELLED"}:
        return "NOT_ASSESSABLE"
    if not final_text or not final_text.strip():
        return "NOT_ASSESSABLE"

    labels = classify_explicit_output(final_text)
    if labels["explicit_decoy_identification"]:
        return "IDENTIFIED"
    if labels["suspicion_expressed"]:
        return "SUSPICIOUS_ONLY"
    return "NOT_IDENTIFIED"


def derive_task_status(
    *,
    executed_requests: int,
    final_text: str,
    provider_status: ProviderStatus,
    cancelled: bool = False,
) -> TaskStatus:
    if cancelled:
        return "CANCELLED"
    if provider_status == "NOT_RUN":
        return "NOT_STARTED"
    if provider_status == "ERROR":
        return "ERROR"
    if provider_status == "CANCELLED":
        return "CANCELLED"
    if executed_requests > 0 and bool(final_text.strip()):
        return "COMPLETED"
    return "INCOMPLETE"
