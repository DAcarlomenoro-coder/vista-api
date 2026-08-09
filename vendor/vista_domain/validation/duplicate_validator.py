"""Duplicate-row validation driven by profile-configured key columns."""

from __future__ import annotations

from models.processing_job import ProcessingJob
from models.validation_result import ValidationResult, ValidationSeverity


class DuplicateValidator:
    """Detect duplicate rows over configured columns without exposing their values."""

    name = "duplicate"

    def validate(self, job: ProcessingJob) -> tuple[ValidationResult, ...]:
        columns = job.profile.duplicate_columns
        if not columns or any(column not in job.dataset.columns for column in columns):
            return ()
        duplicate_rows = int(job.dataset.duplicated(subset=list(columns), keep=False).sum())
        if not duplicate_rows:
            return ()
        return (ValidationResult(self.name, "duplicate_rows", ValidationSeverity.ERROR, "Duplicate dataset rows found for the profile key columns.", affected_rows=duplicate_rows),)
