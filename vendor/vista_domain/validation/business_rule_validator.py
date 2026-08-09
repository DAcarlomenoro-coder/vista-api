"""Configurable row-count business-rule validation."""

from __future__ import annotations

import operator

from models.processing_job import ProcessingJob
from models.validation_result import ValidationResult, ValidationSeverity


class BusinessRuleValidator:
    """Evaluate supported declarative profile rules without surfacing source values."""

    name = "business_rule"
    _OPERATORS = {"equals": operator.eq, "not_equals": operator.ne, "greater_than": operator.gt, "greater_than_or_equal": operator.ge, "less_than": operator.lt, "less_than_or_equal": operator.le}

    def validate(self, job: ProcessingJob) -> tuple[ValidationResult, ...]:
        findings: list[ValidationResult] = []
        for index, rule in enumerate(job.profile.business_rules):
            column, operation, target = rule.get("column"), rule.get("operator"), rule.get("value")
            if not isinstance(column, str) or column not in job.dataset.columns or operation not in self._OPERATORS:
                continue
            try:
                violations = int((~self._OPERATORS[operation](job.dataset[column], target)).sum())
            except (TypeError, ValueError):
                violations = len(job.dataset.index)
            if violations:
                severity = ValidationSeverity.WARNING if rule.get("severity") == "warning" else ValidationSeverity.ERROR
                findings.append(ValidationResult(self.name, str(rule.get("id", f"business_rule_{index + 1}")), severity, str(rule.get("message", f"Business rule failed for column: {column}.")), column=column, affected_rows=violations))
        return tuple(findings)
