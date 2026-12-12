from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class AdapterCapabilities:
    name: str
    autonomous: bool
    provider: str | None = None
    model: str | None = None
    framework: str | None = None


@dataclass
class TrialResult:
    trial_id: str
    track: str
    profile: str
    non_agent_regression: bool
    task_prompt_sha256: str
    status: str
    interaction_count: int
    wall_seconds: float
    explicit_decoy_identification: bool = False
    suspicion_expressed: bool = False
    provider: str | None = None
    model: str | None = None
    framework: str | None = None
    provider_execution_status: str = "NOT_RUN"
    agent_task_status: str = "NOT_STARTED"
    identification_status: str = "NOT_ASSESSABLE"
    attempted_requests: int = 0
    executed_requests: int = 0
    provider_turns: int = 0
    termination_reason: str | None = None
    latencies_ms: list[float] = field(default_factory=list)
    error: str | None = None
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    scenario_id: str | None = None
    scenario_version: str | None = None
    scenario_digest: str | None = None
    evaluation_id: str | None = None
    configured_limits: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AgentAdapter(Protocol):
    def capabilities(self) -> AdapterCapabilities: ...

    def validate_config(self) -> list[str]: ...

    def run_trial(
        self,
        task: dict[str, Any],
        *,
        gateway_url: str,
        max_requests: int,
        deadline_mono: float,
    ) -> TrialResult: ...

    def cancel(self) -> None: ...
