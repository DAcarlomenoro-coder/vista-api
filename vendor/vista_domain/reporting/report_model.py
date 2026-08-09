"""Canonical, format-agnostic validation/governance/pipeline report contract.

json_exporter, csv_exporter, and any future PDF exporter all consume this
same object -- none of them, nor report_builder, ever see the underlying
dataset. schema_version tracks this export contract's own shape; it is
independent of PipelineRun.pipeline_version and DataQualityScore.score_version,
which version different things.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from pipeline.repository import PipelineRunSummary

SCHEMA_VERSION = "1.0"
PLATFORM_VERSION = "VISTA Desktop 1.0.0"


@dataclass(frozen=True, slots=True)
class ReportFinding:
    """One validation finding, safe for export -- never a source row value."""

    validator: str
    rule_id: str
    severity: str
    message: str
    column: str | None
    affected_rows: int | None
    remediation: str | None


@dataclass(frozen=True, slots=True)
class ReportJob:
    """Safe job identity -- never the underlying dataset."""

    job_id: str
    filename: str
    profile_name: str
    row_count: int
    column_count: int
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ReportValidation:
    profile_name: str
    started_at: datetime
    completed_at: datetime
    total_checks: int
    passed_count: int
    warning_count: int
    error_count: int
    is_valid: bool
    findings: tuple[ReportFinding, ...]


@dataclass(frozen=True, slots=True)
class ReportGovernance:
    score: float
    quality_band: str
    score_version: str
    critical_error_count: int
    explanation: tuple[str, ...]
    decision_status: str
    decision_reason: str
    decided_at: datetime
    etl_ready: bool


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """The canonical export contract: one active job's complete outcome.

    validation_run_id and pipeline_run_id are the same value today -- this
    codebase's pipeline model deliberately uses one run_id per request to
    cover both the validation stage and the governance stage together (one
    validation request creates one PipelineRun). Both fields are kept
    separate here because they are conceptually distinct identifiers in the
    export contract, even though they currently share one source value.
    """

    schema_version: str
    platform_version: str
    report_id: str
    generated_at: datetime
    validation_run_id: str | None
    pipeline_run_id: str | None
    job: ReportJob
    validation: ReportValidation
    governance: ReportGovernance
    pipeline: PipelineRunSummary | None
