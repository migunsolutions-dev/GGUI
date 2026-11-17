"""Shared preparation outcome; no UI or dimension-specific dependencies."""
from dataclasses import dataclass, field
from typing import Any, List
from wsl_runtime import WslRunResult

@dataclass
class PreparationResult:
    ok: bool
    cancelled: bool = False
    failed_step: str = ""
    error: str = ""
    step_results: List[WslRunResult] = field(default_factory=list)
    payload: Any = None

