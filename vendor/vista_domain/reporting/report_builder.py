"""Construct the canonical ValidationReport from already-existing safe models.

Never accepts or reads a DataFrame -- only DatasetMetadata (already row-value
safe), ValidationRun, DataQualityScore, ApprovalDecision, and an optional
PipelineRunSummary. A ProcessingJob is deliberately never accepted here,
since it carries a live DataFrame; callers must pass its safe fields
individually.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from governance.readiness import is_etl_ready
from models.approval_decision import ApprovalDecision
from models.data_quality_score import DataQualityScore
from models.dataset_metadata import DatasetMetadata
from models.validation_result import ValidationRun
from pipeline.repository import PipelineRunSummary
from reporting.report_model import (
    PLATFORM_VERSION,
    SCHEMA_VERSION,
    ReportFinding,
    ReportGovernance,
    ReportJob,
    ReportValidation,
    ValidationReport,
)


class NoValidationOutcomeToExportError(ValueError):
    """Raised when there is no completed validation outcome to export yet."""


def build_validation_report(
    job_id: str,
    metadata: DatasetMetadata,
    profile_name: str,
    created_at: datetime,
    validation_run: ValidationRun,
    quality_score: DataQualityScore,
    approval_decision: ApprovalDecision,
    pipeline_summary: PipelineRunSummary | None,
) -> ValidationReport:
    """Build the canonical, format-agnostic export object for one active job.

    etl_ready is recomputed with stale=False: by the time a caller has a
    complete quality_score/approval_decision to export, SessionState's own
    invariants guarantee validation_stale is False (mark_stale() always
    clears score/decision together, so the two conditions never coexist).
    """
    findings = tuple(
        ReportFinding(
            validator=result.validator,
            rule_id=result.rule_id,
            severity=result.severity.value,
            message=result.message,
            column=result.column,
            affected_rows=result.affected_rows,
            remediation=result.remediation,
        )
        for result in validation_run.results
    )

    run_id = pipeline_summary.pipeline_run_id if pipeline_summary is not None else None

    return ValidationReport(
        schema_version=SCHEMA_VERSION,
        platform_version=PLATFORM_VERSION,
        report_id=str(uuid4()),
        generated_at=datetime.now(timezone.utc),
        validation_run_id=run_id,
        pipeline_run_id=run_id,
        job=ReportJob(
            job_id=job_id,
            filename=metadata.filename,
            profile_name=profile_name,
            row_count=metadata.row_count,
            column_count=metadata.column_count,
            created_at=created_at,
        ),
        validation=ReportValidation(
            profile_name=validation_run.profile_name,
            started_at=validation_run.started_at,
            completed_at=validation_run.completed_at,
            total_checks=validation_run.total_checks,
            passed_count=validation_run.passed_count,
            warning_count=validation_run.warning_count,
            error_count=validation_run.error_count,
            is_valid=validation_run.is_valid,
            findings=findings,
        ),
        governance=ReportGovernance(
            score=quality_score.score,
            quality_band=quality_score.quality_band,
            score_version=quality_score.score_version,
            critical_error_count=quality_score.critical_error_count,
            explanation=quality_score.explanation,
            decision_status=approval_decision.status.value,
            decision_reason=approval_decision.reason,
            decided_at=approval_decision.decided_at,
            etl_ready=is_etl_ready(approval_decision, False),
        ),
        pipeline=pipeline_summary,
    )
