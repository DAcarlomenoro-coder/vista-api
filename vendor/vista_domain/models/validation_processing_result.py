"""Combined output of one ProcessingService.run_validation() request."""

from __future__ import annotations

from dataclasses import dataclass

from models.approval_decision import ApprovalDecision
from models.data_quality_score import DataQualityScore
from models.validation_result import ValidationRun


@dataclass(frozen=True, slots=True)
class ValidationProcessingResult:
    """The validation run together with the governance evaluation it produced."""

    validation_run: ValidationRun
    quality_score: DataQualityScore
    approval_decision: ApprovalDecision
