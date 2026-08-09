"""Controlled governance decision model."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from models.data_quality_score import DataQualityScore

class DecisionStatus(StrEnum):
    NOT_EVALUATED="Not evaluated"; APPROVED="Approved"; APPROVED_WITH_WARNINGS="Approved with warnings"; REVIEW_REQUIRED="Review required"; REJECTED="Rejected"; OVERRIDDEN_APPROVAL="Overridden approval"; OVERRIDDEN_REJECTION="Overridden rejection"
@dataclass(frozen=True, slots=True)
class ApprovalDecision:
    status: DecisionStatus; reason: str; job_id: str; validation_reference: str; quality_score: DataQualityScore; error_count: int; warning_count: int; critical_error_count: int; decided_at: datetime; source: str="automated"; reviewed_by: str|None=None; review_notes: str|None=None; override: bool=False; override_reason: str|None=None
