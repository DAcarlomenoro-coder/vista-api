"""Missing-value validation driven by profile-configured columns."""

from __future__ import annotations

from models.processing_job import ProcessingJob
from models.validation_result import ValidationResult, ValidationSeverity


class MissingValueValidator:
    """Report missing values in configured required-value columns."""

    name = "missing_value"

    def validate(self, job: ProcessingJob) -> tuple[ValidationResult, ...]:
        findings: list[ValidationResult] = []
        for column in job.profile.missing_value_columns:
            if column not in job.dataset.columns:
                continue
            missing = int(job.dataset[column].isna().sum())
            if missing:
                findings.append(ValidationResult(self.name, "missing_values", ValidationSeverity.ERROR, f"Missing values found in required column: {column}.", column=column, affected_rows=missing))
        return tuple(findings)
