"""Required-column validation driven by the selected profile."""

from __future__ import annotations

from models.processing_job import ProcessingJob
from models.validation_result import ValidationResult, ValidationSeverity


class RequiredColumnValidator:
    """Report every profile-required column absent from the dataset."""

    name = "required_column"

    def validate(self, job: ProcessingJob) -> tuple[ValidationResult, ...]:
        available = {str(column) for column in job.dataset.columns}
        return tuple(
            ValidationResult(self.name, "required_column", ValidationSeverity.ERROR, f"Required column is missing: {column}.", column=column)
            for column in job.profile.required_columns if column not in available
        )
