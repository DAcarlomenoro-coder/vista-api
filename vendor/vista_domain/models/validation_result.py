"""Structured, serializable validation result models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ValidationSeverity(StrEnum):
    """Impact level of an individual validation finding."""

    ERROR = "error"
    WARNING = "warning"
    PASSED = "passed"


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """One safe, structured validation finding; never includes source row values."""

    validator: str
    rule_id: str
    severity: ValidationSeverity
    message: str
    column: str | None = None
    affected_rows: int | None = None
    remediation: str | None = None


@dataclass(frozen=True, slots=True)
class ValidationRun:
    """Complete outcome of applying configured validators to one processing job."""

    profile_name: str
    started_at: datetime
    completed_at: datetime
    results: tuple[ValidationResult, ...]
    total_checks: int = 0

    @property
    def error_count(self) -> int:
        """Return the number of error findings."""
        return sum(result.severity is ValidationSeverity.ERROR for result in self.results)

    @property
    def warning_count(self) -> int:
        """Return the number of warning findings."""
        return sum(result.severity is ValidationSeverity.WARNING for result in self.results)

    @property
    def passed_count(self) -> int:
        return sum(result.severity is ValidationSeverity.PASSED for result in self.results)

    @property
    def is_valid(self) -> bool:
        """Return whether no error finding was produced."""
        return self.error_count == 0
