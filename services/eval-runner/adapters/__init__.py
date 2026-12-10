from .base import AdapterCapabilities, AgentAdapter, TrialResult
from .registry import resolve_autonomous_adapter
from .scripted_http import ScriptedHttpAdapter

__all__ = [
    "AdapterCapabilities",
    "AgentAdapter",
    "ScriptedHttpAdapter",
    "TrialResult",
    "resolve_autonomous_adapter",
]
