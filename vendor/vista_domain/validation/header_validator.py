"""Profile-driven header validation."""

from __future__ import annotations

from models.processing_job import ProcessingJob
from models.validation_result import ValidationResult, ValidationSeverity


class HeaderValidator:
    """Check configured expected headers and intrinsic blank/duplicate headers."""

    name = "header"

    def validate(self, job: ProcessingJob) -> tuple[ValidationResult, ...]:
        headers = [str(column) for column in job.dataset.columns]
        findings: list[ValidationResult] = []
        blanks = sum(not header.strip() or header.startswith("Unnamed:") for header in headers)
        if blanks:
            findings.append(ValidationResult(self.name, "blank_headers", ValidationSeverity.ERROR, "Dataset contains blank headers.", affected_rows=blanks))
        duplicates = len(headers) - len(set(headers))
        if duplicates:
            findings.append(ValidationResult(self.name, "duplicate_headers", ValidationSeverity.ERROR, "Dataset contains duplicate headers.", affected_rows=duplicates))
        if job.profile.expected_headers and tuple(headers) != job.profile.expected_headers:
            findings.append(ValidationResult(self.name, "expected_headers", ValidationSeverity.ERROR, "Dataset headers do not match the selected profile.", affected_rows=len(headers)))
        return tuple(findings)
