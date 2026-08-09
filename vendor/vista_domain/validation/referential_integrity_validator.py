"""Configurable referential-integrity validation, driven by Business Profiles."""

from __future__ import annotations

from ingestion.reference_data_repository import ReferenceDataRepository
from models.processing_job import ProcessingJob
from models.validation_result import ValidationResult, ValidationSeverity


class ReferentialIntegrityConfigurationError(ValueError):
    """A configured rule's reference_column does not exist in the resolved
    reference dataset.

    This is a repository/reference configuration error: the same profile and
    the same reference data produce this on every call regardless of what
    dataset is being validated, so it is a technical fault, never a
    data-quality finding -- it is raised clearly rather than silently
    skipped. (A missing *source_column* is different: it varies with
    whatever dataset the caller uploads, so it is reported as an ordinary
    ERROR finding instead -- see validate() below.)
    """


class DuplicateReferenceKeyError(ValueError):
    """A resolved reference dataset has duplicate values in its declared key column.

    A reference dataset with duplicate keys cannot be authoritative; this is
    a technical failure of the reference data itself, not a finding about
    the dataset being validated.
    """


class ReferentialIntegrityValidator:
    """Check that non-null source-column values exist in a named reference dataset's key column.

    Purely configuration-driven: no ESIP Sales (or any other domain) table or
    column name is hardcoded here. Business Profiles name logical reference
    datasets only; resolving that name to real data is the injected
    repository's job, never this validator's.
    """

    name = "referential_integrity"

    def __init__(self, reference_data: ReferenceDataRepository) -> None:
        self._reference_data = reference_data

    def validate(self, job: ProcessingJob) -> tuple[ValidationResult, ...]:
        findings: list[ValidationResult] = []
        for rule in job.profile.referential_integrity_rules:
            rule_id, source_column = rule["id"], rule["source_column"]
            reference_dataset_name, reference_column = rule["reference_dataset"], rule["reference_column"]

            if source_column not in job.dataset.columns:
                # A schema/profile mismatch (e.g. the wrong dataset uploaded
                # against this profile) -- the same condition
                # RequiredColumnValidator already reports as a finding for
                # any of its own required_columns, not a configuration
                # fault. Reporting it here the same way lets the rest of the
                # validator suite and governance still run to completion,
                # instead of aborting the whole validation pipeline.
                findings.append(
                    ValidationResult(
                        self.name,
                        str(rule_id),
                        ValidationSeverity.ERROR,
                        f"Referential integrity rule '{rule_id}' could not be evaluated: source column "
                        f"'{source_column}' is not present in the dataset being validated.",
                        column=source_column,
                    )
                )
                continue

            reference_frame = self._reference_data.get(reference_dataset_name)

            if reference_column not in reference_frame.columns:
                raise ReferentialIntegrityConfigurationError(
                    f"Referential integrity rule '{rule_id}' references reference_column "
                    f"'{reference_column}', which is not present in reference dataset '{reference_dataset_name}'."
                )

            reference_keys = reference_frame[reference_column].dropna()
            if reference_keys.duplicated().any():
                raise DuplicateReferenceKeyError(
                    f"Reference dataset '{reference_dataset_name}' has duplicate values in key column "
                    f"'{reference_column}'; it cannot be used as an authoritative reference."
                )

            source_keys = job.dataset[source_column]
            present = source_keys.notna()
            violated = present & ~source_keys.isin(set(reference_keys))
            affected_rows = int(violated.sum())
            if not affected_rows:
                continue

            severity = ValidationSeverity.WARNING if rule.get("severity") == "warning" else ValidationSeverity.ERROR
            message = str(rule.get("message", f"{source_column} must exist in {reference_dataset_name}."))
            findings.append(ValidationResult(self.name, str(rule_id), severity, message, column=source_column, affected_rows=affected_rows))
        return tuple(findings)
