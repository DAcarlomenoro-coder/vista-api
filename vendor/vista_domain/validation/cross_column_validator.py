"""Configurable cross-column arithmetic validation, driven by Business Profiles."""

from __future__ import annotations

import operator

import pandas as pd

from models.processing_job import ProcessingJob
from models.validation_result import ValidationResult, ValidationSeverity


class CrossColumnValidator:
    """Check result_column against operation(operand_1, operand_2) * scale, within tolerance.

    Purely configuration-driven: no ESIP Sales (or any other domain) formula is
    hardcoded here. Profile-schema shape (required keys, supported operation,
    operand count, tolerance/scale validity) is enforced by ProfileLoader at
    load time, not here -- this validator only handles runtime dataset
    conditions (missing columns, nonnumeric/null values, zero division).
    """

    name = "cross_column"
    _OPERATIONS = {"add": operator.add, "subtract": operator.sub, "multiply": operator.mul, "divide": operator.truediv}

    def validate(self, job: ProcessingJob) -> tuple[ValidationResult, ...]:
        findings: list[ValidationResult] = []
        for rule in job.profile.cross_column_rules:
            result_column, operation = rule["result_column"], rule["operation"]
            left_column, right_column = rule["operands"]
            if result_column not in job.dataset.columns or left_column not in job.dataset.columns or right_column not in job.dataset.columns:
                continue

            actual = pd.to_numeric(job.dataset[result_column], errors="coerce")
            left = pd.to_numeric(job.dataset[left_column], errors="coerce")
            right = pd.to_numeric(job.dataset[right_column], errors="coerce")

            computable = actual.notna() & left.notna() & right.notna()
            if operation == "divide":
                computable &= right != 0

            if not computable.any():
                continue

            expected = self._OPERATIONS[operation](left[computable], right[computable]) * rule.get("scale", 1)
            violated = (expected - actual[computable]).abs() > rule["tolerance"]
            affected_rows = int(violated.sum())
            if not affected_rows:
                continue

            severity = ValidationSeverity.WARNING if rule.get("severity") == "warning" else ValidationSeverity.ERROR
            message = str(rule.get("message", f"Cross-column rule failed for column: {result_column}."))
            findings.append(ValidationResult(self.name, str(rule["id"]), severity, message, column=result_column, affected_rows=affected_rows))
        return tuple(findings)
