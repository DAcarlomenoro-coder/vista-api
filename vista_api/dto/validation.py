"""Validation/governance/pipeline DTOs -- each mirrors an existing Desktop
dataclass field-for-field (models.validation_result.ValidationResult/
ValidationRun, models.data_quality_score.DataQualityScore,
models.approval_decision.ApprovalDecision, pipeline.repository.
StageResultSummary/PipelineRunSummary). Enum/decision values are serialized
as their existing string values -- no frontend-only state is invented.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ValidationResultDTO(BaseModel):
    validator: str
    rule_id: str
    severity: str
    message: str
    column: str | None = None
    affected_rows: int | None = None
    remediation: str | None = None


class ValidationRunDTO(BaseModel):
    profile_name: str
    started_at: datetime
    completed_at: datetime
    results: list[ValidationResultDTO] = Field(default_factory=list)
    total_checks: int = 0
    error_count: int
    warning_count: int
    passed_count: int
    is_valid: bool


class DataQualityScoreDTO(BaseModel):
    score: float
    quality_band: str
    total_checks: int
    passed_checks: int
    warning_checks: int
    error_checks: int
    critical_error_count: int
    calculated_at: datetime
    explanation: list[str] = Field(default_factory=list)
    score_version: str


class ApprovalDecisionDTO(BaseModel):
    status: str
    reason: str
    job_id: str
    validation_reference: str
    quality_score: DataQualityScoreDTO
    error_count: int
    warning_count: int
    critical_error_count: int
    decided_at: datetime
    source: str = "automated"
    reviewed_by: str | None = None
    review_notes: str | None = None
    override: bool = False
    override_reason: str | None = None


class PipelineStageSummaryDTO(BaseModel):
    stage_id: str
    stage_name: str
    status: str
    duration_seconds: float
    warning_count: int
    error_count: int
    message: str
    required_stage: bool
    stage_version: str
    records_processed: int | None = None
    failure_code: str | None = None
    retryable: bool = False


class PipelineRunSummaryDTO(BaseModel):
    pipeline_run_id: str
    job_id: str
    job_revision: str
    validation_run_id: str | None = None
    approval_reference: str | None = None
    pipeline_state: str
    current_or_final_stage_id: str | None = None
    current_or_final_stage_name: str | None = None
    started_at: datetime
    completed_at: datetime
    duration_seconds: float
    warning_count: int
    error_count: int
    failure_summary: str | None = None
    pipeline_version: str
    is_current: bool
    created_at: datetime
    updated_at: datetime
    stage_summaries: list[PipelineStageSummaryDTO] = Field(default_factory=list)


class ValidationOutcomeDTO(BaseModel):
    job_id: str
    profile_name: str
    validation_run: ValidationRunDTO
    quality_score: DataQualityScoreDTO
    approval_decision: ApprovalDecisionDTO
    etl_ready: bool
    pipeline_summary: PipelineRunSummaryDTO | None = None
