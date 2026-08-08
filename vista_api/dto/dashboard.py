"""Dashboard DTOs -- composed entirely from existing domain fields
(models.job_summary.JobSummary, models.session_state.ActiveWorkspaceSnapshot,
models.data_quality_score.DataQualityScore, models.approval_decision.
ApprovalDecision, models.validation_result.ValidationRun,
pipeline.repository.PipelineRunSummary). No new business metric is invented;
the session-overview counts are a plain aggregation over existing
JobSummary.effective_decision/quality_score values.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from vista_api.dto.validation import PipelineRunSummaryDTO


class SessionOverviewDTO(BaseModel):
    total_jobs: int
    approved: int
    review_required: int
    rejected: int
    average_quality_score: float | None = None


class ActiveDatasetDTO(BaseModel):
    job_id: str
    filename: str
    profile_name: str
    row_count: int
    column_count: int
    validation_status: str


class GovernanceSummaryDTO(BaseModel):
    quality_score: float
    quality_band: str
    decision: str
    etl_ready: bool


class ValidationCoverageDTO(BaseModel):
    validators_executed: int
    passed: int
    warnings: int
    errors: int
    critical_errors: int


class RecentJobDTO(BaseModel):
    job_id: str
    filename: str
    profile: str
    created_at: datetime
    row_count: int
    column_count: int
    validation_status: str
    quality_score: float | None = None
    quality_band: str | None = None
    automated_decision: str | None = None
    effective_decision: str | None = None
    etl_ready: bool
    stale: bool


class DashboardResponse(BaseModel):
    session_overview: SessionOverviewDTO
    active_dataset: ActiveDatasetDTO | None = None
    governance: GovernanceSummaryDTO | None = None
    validation_coverage: ValidationCoverageDTO | None = None
    pipeline_summary: PipelineRunSummaryDTO | None = None
    recent_jobs: list[RecentJobDTO] = Field(default_factory=list)
