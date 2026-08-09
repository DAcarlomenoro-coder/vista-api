"""Orchestration service for pure, profile-driven validators."""

from __future__ import annotations

from datetime import datetime, timezone

from ingestion.reference_data_repository import NullReferenceDataRepository, ReferenceDataRepository
from models.processing_job import ProcessingJob
from models.validation_result import ValidationResult, ValidationRun, ValidationSeverity
from validation.base import Validator
from validation.business_rule_validator import BusinessRuleValidator
from validation.cross_column_validator import CrossColumnValidator
from validation.datatype_validator import DataTypeValidator
from validation.duplicate_validator import DuplicateValidator
from validation.header_validator import HeaderValidator
from validation.missing_value_validator import MissingValueValidator
from validation.referential_integrity_validator import ReferentialIntegrityValidator
from validation.required_column_validator import RequiredColumnValidator


class ValidationEngine:
    """Run the standard validator suite against a ProcessingJob."""

    def __init__(self, validators: tuple[Validator, ...] | None = None, reference_data: ReferenceDataRepository | None = None) -> None:
        self._validators = validators or (
            HeaderValidator(), RequiredColumnValidator(), DuplicateValidator(), MissingValueValidator(),
            DataTypeValidator(), BusinessRuleValidator(), CrossColumnValidator(),
            ReferentialIntegrityValidator(reference_data or NullReferenceDataRepository()),
        )

    def validate(self, job: ProcessingJob) -> ValidationRun:
        """Return all findings; validators never mutate the source path or frame."""
        started_at = datetime.now(timezone.utc)
        results: list[ValidationResult] = []
        for validator in self._validators:
            findings = validator.validate(job)
            results.extend(findings or (ValidationResult(validator.name, "validator_completed", ValidationSeverity.PASSED, "Validator completed with no findings."),))
        return ValidationRun(job.profile.name, started_at, datetime.now(timezone.utc), tuple(results), len(self._validators))
