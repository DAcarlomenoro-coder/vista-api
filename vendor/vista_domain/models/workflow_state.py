"""Framework-independent workflow state for ESIP operations."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class StageState(StrEnum):
    NOT_STARTED = "Not started"
    CURRENT = "Current"
    COMPLETE = "Complete"
    FAILED = "Failed"
    DISABLED = "Disabled"


@dataclass(frozen=True, slots=True)
class WorkflowState:
    """State of each pipeline stage, independent of its visual representation."""

    stages: tuple[str, ...]
    states: dict[str, StageState]

    @classmethod
    def initial(cls, stages: tuple[str, ...]) -> "WorkflowState":
        states = {stage: StageState.DISABLED for stage in stages}
        states["Upload"] = StageState.CURRENT
        states["Validate"] = StageState.NOT_STARTED
        return cls(stages, states)

    def upload_succeeded(self) -> "WorkflowState":
        states = dict(self.states)
        states["Upload"] = StageState.COMPLETE
        states["Validate"] = StageState.CURRENT
        return WorkflowState(self.stages, states)
