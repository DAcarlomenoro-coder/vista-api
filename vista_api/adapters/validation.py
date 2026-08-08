"""Validation/governance domain adapter: reuses
ProcessingService.run_validation()/store_validation_outcome()/
clear_validation_state()/get_latest_pipeline_summary() and the existing
governance.readiness.is_etl_ready() gate verbatim. No validation, scoring,
governance, or pipeline rule is reimplemented here.
"""

from __future__ import annotations

from vista_api.desktop_bootstrap import ensure_desktop_domain_importable

ensure_desktop_domain_importable()  # must run before the Desktop imports below

from governance.readiness import is_etl_ready  # noqa: E402
from models.approval_decision import ApprovalDecision  # noqa: E402
from models.data_quality_score import DataQualityScore  # noqa: E402
from models.processing_job import ProcessingJob  # noqa: E402
from models.validation_processing_result import ValidationProcessingResult  # noqa: E402
from models.validation_result import ValidationResult, ValidationRun  # noqa: E402
from pipeline.repository import PipelineRunSummary, StageResultSummary  # noqa: E402
from services.processing_service import ProcessingService  # noqa: E402

from vista_api.dto.validation import (
    ApprovalDecisionDTO,
    DataQualityScoreDTO,
    PipelineRunSummaryDTO,
    PipelineStageSummaryDTO,
    ValidationOutcomeDTO,
    ValidationResultDTO,
    ValidationRunDTO,
)


class NoActiveJobError(Exception):
    """No dataset has been prepared into an active job for this session."""


class NoValidationOutcomeError(Exception):
    """The active job exists but has not been validated yet."""


def _active_job(service: ProcessingService) -> ProcessingJob | None:
    """No public ProcessingService getter exists for the active job (only
    create_job(), a write) -- see the identical, already-approved exception
    in adapters/jobs.py's active_job_response()."""
    return service._session.active_job  # noqa: SLF001


def require_active_job(service: ProcessingService) -> ProcessingJob:
    job = _active_job(service)
    if job is None:
        raise NoActiveJobError("No dataset is prepared for validation. Upload a dataset and prepare a job first.")
    return job


def run_validation(service: ProcessingService) -> ValidationOutcomeDTO:
    job = require_active_job(service)
    result = service.run_validation(job)
    service.store_validation_outcome(result)
    return _outcome_to_dto(service, job, result)


def get_current_outcome(service: ProcessingService) -> ValidationOutcomeDTO:
    job = require_active_job(service)
    run, score, decision = service._session.validation_run, service._session.quality_score, service._session.approval_decision  # noqa: SLF001
    if run is None or score is None or decision is None:
        raise NoValidationOutcomeError("Validation has not been run for the active job yet.")
    return _outcome_to_dto(service, job, ValidationProcessingResult(run, score, decision))


def reset_validation(service: ProcessingService) -> None:
    require_active_job(service)
    service.clear_validation_state()


def _outcome_to_dto(service: ProcessingService, job: ProcessingJob, result: ValidationProcessingResult) -> ValidationOutcomeDTO:
    stale = service._session.validation_stale  # noqa: SLF001
    etl_ready = is_etl_ready(result.approval_decision, stale)
    pipeline_summary = service.get_latest_pipeline_summary(job.job_id)
    return ValidationOutcomeDTO(
        job_id=job.job_id, profile_name=job.profile.name,
        validation_run=validation_run_to_dto(result.validation_run),
        quality_score=quality_score_to_dto(result.quality_score),
        approval_decision=approval_decision_to_dto(result.approval_decision),
        etl_ready=etl_ready,
        pipeline_summary=pipeline_summary_to_dto(pipeline_summary) if pipeline_summary else None,
    )


def validation_result_to_dto(result: ValidationResult) -> ValidationResultDTO:
    return ValidationResultDTO(
        validator=result.validator, rule_id=result.rule_id, severity=result.severity.value, message=result.message,
        column=result.column, affected_rows=result.affected_rows, remediation=result.remediation,
    )


def validation_run_to_dto(run: ValidationRun) -> ValidationRunDTO:
    return ValidationRunDTO(
        profile_name=run.profile_name, started_at=run.started_at, completed_at=run.completed_at,
        results=[validation_result_to_dto(result) for result in run.results], total_checks=run.total_checks,
        error_count=run.error_count, warning_count=run.warning_count, passed_count=run.passed_count, is_valid=run.is_valid,
    )


def quality_score_to_dto(score: DataQualityScore) -> DataQualityScoreDTO:
    return DataQualityScoreDTO(
        score=score.score, quality_band=score.quality_band, total_checks=score.total_checks,
        passed_checks=score.passed_checks, warning_checks=score.warning_checks, error_checks=score.error_checks,
        critical_error_count=score.critical_error_count, calculated_at=score.calculated_at,
        explanation=list(score.explanation), score_version=score.score_version,
    )


def approval_decision_to_dto(decision: ApprovalDecision) -> ApprovalDecisionDTO:
    return ApprovalDecisionDTO(
        status=decision.status.value, reason=decision.reason, job_id=decision.job_id,
        validation_reference=decision.validation_reference, quality_score=quality_score_to_dto(decision.quality_score),
        error_count=decision.error_count, warning_count=decision.warning_count,
        critical_error_count=decision.critical_error_count, decided_at=decision.decided_at, source=decision.source,
        reviewed_by=decision.reviewed_by, review_notes=decision.review_notes, override=decision.override,
        override_reason=decision.override_reason,
    )


def stage_summary_to_dto(stage: StageResultSummary) -> PipelineStageSummaryDTO:
    return PipelineStageSummaryDTO(
        stage_id=stage.stage_id, stage_name=stage.stage_name, status=stage.status,
        duration_seconds=stage.duration_seconds, warning_count=stage.warning_count, error_count=stage.error_count,
        message=stage.message, required_stage=stage.required_stage, stage_version=stage.stage_version,
        records_processed=stage.records_processed, failure_code=stage.failure_code, retryable=stage.retryable,
    )


def pipeline_summary_to_dto(summary: PipelineRunSummary) -> PipelineRunSummaryDTO:
    return PipelineRunSummaryDTO(
        pipeline_run_id=summary.pipeline_run_id, job_id=summary.job_id, job_revision=summary.job_revision,
        validation_run_id=summary.validation_run_id, approval_reference=summary.approval_reference,
        pipeline_state=summary.pipeline_state, current_or_final_stage_id=summary.current_or_final_stage_id,
        current_or_final_stage_name=summary.current_or_final_stage_name, started_at=summary.started_at,
        completed_at=summary.completed_at, duration_seconds=summary.duration_seconds,
        warning_count=summary.warning_count, error_count=summary.error_count, failure_summary=summary.failure_summary,
        pipeline_version=summary.pipeline_version, is_current=summary.is_current, created_at=summary.created_at,
        updated_at=summary.updated_at, stage_summaries=[stage_summary_to_dto(stage) for stage in summary.stage_summaries],
    )


__all__ = [
    "NoActiveJobError",
    "NoValidationOutcomeError",
    "get_current_outcome",
    "require_active_job",
    "reset_validation",
    "run_validation",
]
