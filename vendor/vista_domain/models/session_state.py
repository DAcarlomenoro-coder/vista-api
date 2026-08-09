"""In-memory session state for jobs, validation runs, and staleness."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from ingestion.file_loader import DatasetLoadResult
from models.processing_job import ProcessingJob
from models.validation_result import ValidationRun
from models.data_quality_score import DataQualityScore
from models.approval_decision import ApprovalDecision
from models.job_summary import JobSummary
from governance.readiness import is_etl_ready
from profiles.profile_model import BusinessProfile

@dataclass(frozen=True, slots=True)
class ActiveWorkspaceSnapshot:
    job_id: str | None; filename: str | None; source_path: str | None; profile_name: str | None
    row_count: int | None; column_count: int | None; validation_status: str; warning_count: int; error_count: int; stale: bool; updated_at: datetime
    extension: str|None=None; file_size_bytes:int|None=None; modified_at:datetime|None=None; encoding:str|None=None; worksheet_name:str|None=None; column_names:tuple[str,...]=(); worksheet_names:tuple[str,...]=()


@dataclass(slots=True)
class SessionState:
    """Own active processing-job lifecycle; this state is not persisted to disk."""

    active_job: ProcessingJob | None = None
    validation_run: ValidationRun | None = None
    validation_stale: bool = False
    quality_score: DataQualityScore | None = None
    approval_decision: ApprovalDecision | None = None
    history: list[JobSummary] = None  # type: ignore[assignment]
    _worksheet_names: tuple[str,...] = ()

    def __post_init__(self) -> None:
        self.history = []

    def has_active_job(self) -> bool: return self.active_job is not None

    def get_active_workspace(self) -> ActiveWorkspaceSnapshot:
        job=self.active_job; run=self.validation_run
        return ActiveWorkspaceSnapshot(
            job_id=job.job_id if job else None,
            filename=job.metadata.filename if job else None,
            source_path=str(job.metadata.source_path) if job else None,
            profile_name=job.profile.name if job else None,
            row_count=job.metadata.row_count if job else None,
            column_count=job.metadata.column_count if job else None,
            validation_status="Stale" if self.validation_stale else "Completed" if run else "Not run",
            warning_count=run.warning_count if run else 0,
            error_count=run.error_count if run else 0,
            stale=self.validation_stale,
            updated_at=datetime.now(timezone.utc),
            extension=job.metadata.extension if job else None,
            file_size_bytes=job.metadata.file_size_bytes if job else None,
            modified_at=job.metadata.modified_at if job else None,
            encoding=job.metadata.encoding if job else None,
            worksheet_name=job.metadata.worksheet_name if job else None,
            column_names=job.metadata.column_names if job else (),
            worksheet_names=self._worksheet_names,
        )

    def clear_active_job(self) -> None: self.invalidate()

    def start_new_job(self) -> None: self.invalidate()

    def update_history(self, limit: int = 50) -> None:
        """Upsert only a safe summary for the current job."""
        if not self.active_job: return
        decision=self.approval_decision
        score=self.quality_score
        item=JobSummary(
            job_id=self.active_job.job_id,
            filename=self.active_job.metadata.filename,
            profile=self.active_job.profile.name,
            created_at=self.active_job.created_at,
            row_count=self.active_job.metadata.row_count,
            column_count=self.active_job.metadata.column_count,
            validation_status="Stale" if self.validation_stale else ("Completed" if self.validation_run else "Not run"),
            quality_score=score.score if score else None,
            quality_band=score.quality_band if score else None,
            automated_decision=decision.status.value if decision else None,
            effective_decision=decision.status.value if decision else None,
            etl_ready=is_etl_ready(decision,self.validation_stale),
            stale=self.validation_stale,
        )
        self.history=[entry for entry in self.history if entry.job_id!=item.job_id]+[item]
        self.history=self.history[-limit:]

    def create_job(self, loaded: DatasetLoadResult, profile: BusinessProfile) -> ProcessingJob:
        """Create a new job revision from an uploaded source and selected profile."""
        self.active_job = ProcessingJob(loaded.metadata, loaded.dataset.copy(deep=True), profile)
        self._worksheet_names = loaded.worksheets
        self.validation_run = None
        self.validation_stale = False
        self.quality_score = None; self.approval_decision = None
        return self.active_job

    def invalidate(self) -> None:
        """Clear the active job when the selected source is cleared."""
        self.active_job = None
        self.validation_run = None
        self.validation_stale = False
        self.quality_score = None; self.approval_decision = None
        self._worksheet_names = ()

    def mark_stale(self) -> None:
        """Retain historical run but force revalidation after context changes."""
        if self.validation_run:
            self.validation_stale = True
        self.quality_score = None; self.approval_decision = None

    def store_run(self, run: ValidationRun) -> None:
        """Store a current run for the active job."""
        self.validation_run = run
        self.validation_stale = False
        self.quality_score = None; self.approval_decision = None

    def store_validation_outcome(
        self, validation_run: ValidationRun, quality_score: DataQualityScore, approval_decision: ApprovalDecision,
    ) -> None:
        """Atomically replace validation and governance state for the active job.

        Does not touch active_job, its dataset/metadata/profile, worksheet
        names, or history.
        """
        self.validation_run = validation_run
        self.validation_stale = False
        self.quality_score = quality_score
        self.approval_decision = approval_decision

    def clear_validation_state(self) -> None:
        """Undo a completed or stale validation run without touching the active job."""
        self.validation_run = None
        self.validation_stale = False
        self.quality_score = None
        self.approval_decision = None
