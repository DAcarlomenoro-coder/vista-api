"""Contracts shared by independent ESIP validators."""

from __future__ import annotations

from typing import Protocol

from models.processing_job import ProcessingJob
from models.validation_result import ValidationResult


class Validator(Protocol):
    """A pure validator that inspects a job without changing its source data."""

    name: str

    def validate(self, job: ProcessingJob) -> tuple[ValidationResult, ...]:
        """Return structured findings for one processing job."""
