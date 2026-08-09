"""Formal GUI-independent contract for controlled pipeline stages."""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pipeline.models import PipelineContext, StageResult, StageStatus
from models.validation_result import ValidationRun
from validation.engine import ValidationEngine

class PipelineStage(ABC):
    """A deterministic stage with no access to application globals."""
    stage_id: str; stage_name: str; stage_order: int; required: bool = True; stage_version: str = "1.0"; prerequisites: tuple[str,...] = ()
    def validate_definition(self) -> None:
        if not isinstance(self.stage_id,str) or not self.stage_id.strip() or not isinstance(self.stage_name,str) or not self.stage_name.strip() or not isinstance(self.stage_order,int) or self.stage_order<0 or not isinstance(self.required,bool) or not self.stage_version: raise ValueError("Invalid pipeline stage definition")
    def validate_prerequisites(self, context: PipelineContext) -> tuple[str,...]: return ()
    @abstractmethod
    def execute(self, context: PipelineContext) -> StageResult: ...
    def cleanup(self, context: PipelineContext, result: StageResult) -> None: pass
    def rollback(self, context: PipelineContext, result: StageResult) -> None: pass


@dataclass(frozen=True, slots=True)
class ValidationStageResult(StageResult):
    """A ValidationStage's execution output: the StageResult plus the real
    ValidationRun it produced. Execution output belongs to this per-call
    result object, never to mutable state on the long-lived stage instance."""

    validation_run: ValidationRun = field(kw_only=True)


class ValidationStage(PipelineStage):
    """Executes the real ValidationEngine as a registered pipeline stage."""

    stage_id = "validation"
    stage_name = "Validation"
    stage_order = 0

    def __init__(self, validation_engine: ValidationEngine | None = None) -> None:
        self._validation_engine = validation_engine or ValidationEngine()

    def execute(self, context: PipelineContext) -> ValidationStageResult:
        """Run validation for context.job and return the result, unstored on self."""
        if context.job is None:
            raise ValueError("ValidationStage requires a ProcessingJob.")
        started_at = datetime.now(timezone.utc)
        validation_run = self._validation_engine.validate(context.job)
        completed_at = datetime.now(timezone.utc)
        return ValidationStageResult(
            stage_id=self.stage_id, stage_name=self.stage_name, status=StageStatus.COMPLETED,
            message="Validation completed.", started_at=started_at, completed_at=completed_at,
            validation_run=validation_run,
        )
