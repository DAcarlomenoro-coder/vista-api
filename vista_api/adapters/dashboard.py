"""Dashboard domain adapter: pure aggregation/read of existing session state
(SessionState.history, SessionState.get_active_workspace(),
ProcessingService.get_latest_pipeline_summary()). No validation, scoring, or
governance value is recomputed here -- every number already exists on the
domain objects; this module only reshapes and counts them.
"""

from __future__ import annotations

from vista_api.desktop_bootstrap import ensure_desktop_domain_importable

ensure_desktop_domain_importable()  # must run before the Desktop imports below

from governance.readiness import is_etl_ready  # noqa: E402
from services.processing_service import ProcessingService  # noqa: E402

from vista_api.adapters.validation import pipeline_summary_to_dto
from vista_api.dto.dashboard import (
    ActiveDatasetDTO,
    DashboardResponse,
    GovernanceSummaryDTO,
    RecentJobDTO,
    SessionOverviewDTO,
    ValidationCoverageDTO,
)

_APPROVED_STATUSES = {"Approved", "Approved with warnings", "Overridden approval"}
_REJECTED_STATUSES = {"Rejected", "Overridden rejection"}
_REVIEW_STATUSES = {"Review required"}


def build_dashboard(service: ProcessingService) -> DashboardResponse:
    session = service._session  # noqa: SLF001 -- no public getter exists; see adapters/jobs.py's identical precedent
    history = session.history

    overview = _build_overview(history)
    active_dataset, governance, coverage, pipeline_summary = _build_active_sections(service, session)
    recent_jobs = [_job_summary_to_dto(item) for item in reversed(history[-5:])]

    return DashboardResponse(
        session_overview=overview, active_dataset=active_dataset, governance=governance,
        validation_coverage=coverage, pipeline_summary=pipeline_summary, recent_jobs=recent_jobs,
    )


def _build_overview(history) -> SessionOverviewDTO:
    approved = sum(1 for item in history if item.effective_decision in _APPROVED_STATUSES)
    review_required = sum(1 for item in history if item.effective_decision in _REVIEW_STATUSES)
    rejected = sum(1 for item in history if item.effective_decision in _REJECTED_STATUSES)
    scored = [item.quality_score for item in history if item.quality_score is not None]
    average_score = sum(scored) / len(scored) if scored else None
    return SessionOverviewDTO(
        total_jobs=len(history), approved=approved, review_required=review_required, rejected=rejected,
        average_quality_score=average_score,
    )


def _build_active_sections(service: ProcessingService, session):
    if session.active_job is None:
        return None, None, None, None

    snapshot = session.get_active_workspace()
    active_dataset = ActiveDatasetDTO(
        job_id=snapshot.job_id, filename=snapshot.filename, profile_name=snapshot.profile_name,
        row_count=snapshot.row_count, column_count=snapshot.column_count, validation_status=snapshot.validation_status,
    )

    governance: GovernanceSummaryDTO | None = None
    coverage: ValidationCoverageDTO | None = None
    pipeline_summary = None
    run, score, decision = session.validation_run, session.quality_score, session.approval_decision
    if run is not None and score is not None and decision is not None:
        governance = GovernanceSummaryDTO(
            quality_score=score.score, quality_band=score.quality_band, decision=decision.status.value,
            etl_ready=is_etl_ready(decision, session.validation_stale),
        )
        coverage = ValidationCoverageDTO(
            validators_executed=run.total_checks, passed=run.passed_count, warnings=run.warning_count,
            errors=run.error_count, critical_errors=score.critical_error_count,
        )
        summary = service.get_latest_pipeline_summary(snapshot.job_id)
        pipeline_summary = pipeline_summary_to_dto(summary) if summary else None

    return active_dataset, governance, coverage, pipeline_summary


def _job_summary_to_dto(item) -> RecentJobDTO:
    return RecentJobDTO(
        job_id=item.job_id, filename=item.filename, profile=item.profile, created_at=item.created_at,
        row_count=item.row_count, column_count=item.column_count, validation_status=item.validation_status,
        quality_score=item.quality_score, quality_band=item.quality_band,
        automated_decision=item.automated_decision, effective_decision=item.effective_decision,
        etl_ready=item.etl_ready, stale=item.stale,
    )


__all__ = ["build_dashboard"]
