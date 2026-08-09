"""Data-type validation driven by profile expected data types."""

from __future__ import annotations

import pandas as pd

from models.processing_job import ProcessingJob
from models.validation_result import ValidationResult, ValidationSeverity


class DataTypeValidator:
    """Validate supported configured logical types without mutating dataset values."""

    name = "data_type"

    def validate(self, job: ProcessingJob) -> tuple[ValidationResult, ...]:
        findings: list[ValidationResult] = []
        for column, expected_type in (job.profile.expected_data_types or {}).items():
            if column not in job.dataset.columns:
                continue
            invalid = self._invalid_count(job.dataset[column], expected_type)
            if invalid:
                findings.append(ValidationResult(self.name, "expected_data_type", ValidationSeverity.ERROR, f"Column '{column}' does not conform to configured type '{expected_type}'.", column=column, affected_rows=invalid))
        return tuple(findings)

    @staticmethod
    def _invalid_count(series: pd.Series, expected_type: str) -> int:
        populated = series.dropna()
        if expected_type == "string":
            return int((~populated.map(lambda value: isinstance(value, str))).sum())
        if expected_type == "number":
            return int(pd.to_numeric(populated, errors="coerce").isna().sum())
        if expected_type == "datetime":
            return int(pd.to_datetime(populated, errors="coerce").isna().sum())
        if expected_type == "boolean":
            accepted = {True, False, "true", "false", "yes", "no", "0", "1", 0, 1}
            return int((~populated.map(lambda value: str(value).lower() in {str(item).lower() for item in accepted})).sum())
        return len(populated)
