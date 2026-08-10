"""Build the ETL-ready handoff workbook: the exact validated dataset,
alongside its governance/validation summary and (where available) metadata
context.

This is a packaging operation, never a transformation. The Data sheet is
the same DataFrame ValidationEngine validated -- written out with its
original column order and values, no rows dropped, nothing cleansed or
recalculated. Only available for an outcome the caller has already
confirmed is ETL Ready (see governance.readiness.is_etl_ready); this module
itself does not evaluate readiness.
"""

from __future__ import annotations

import pandas as pd
from openpyxl import Workbook
from openpyxl.utils.dataframe import dataframe_to_rows

from metadata.metadata_model import MetadataSchema
from reporting.report_model import ValidationReport


class ETLReadyExportNotAllowedError(ValueError):
    """Raised when the current outcome is not ETL Ready.

    A rejected, review-required, or stale outcome must never produce an
    "ETL-ready dataset" workbook.
    """


def build_etl_ready_workbook(
    report: ValidationReport,
    dataset: pd.DataFrame,
    metadata_schema: MetadataSchema | None,
    metadata_schema_name: str | None,
) -> Workbook:
    """Return a four-sheet workbook: Data, Validation Summary, Findings, Metadata.

    ``dataset`` must be the exact DataFrame the report's validation run was
    computed from -- this function never re-reads, re-derives, or alters it.
    ``metadata_schema`` is the resolved schema for ``metadata_schema_name``,
    or None if the profile has no linked schema or it could not be resolved;
    the Metadata sheet states plainly which case applies rather than
    inferring structure from the dataset itself.
    """
    workbook = Workbook()
    _write_data_sheet(workbook, dataset)
    _write_validation_summary_sheet(workbook, report, metadata_schema_name)
    _write_findings_sheet(workbook, report)
    _write_metadata_sheet(workbook, metadata_schema)
    return workbook


def _write_data_sheet(workbook: Workbook, dataset: pd.DataFrame) -> None:
    sheet = workbook.active
    sheet.title = "Data"
    for row in dataframe_to_rows(dataset, index=False, header=True):
        sheet.append(row)


def _write_validation_summary_sheet(
    workbook: Workbook, report: ValidationReport, metadata_schema_name: str | None
) -> None:
    sheet = workbook.create_sheet("Validation Summary")
    sheet.append(("Field", "Value"))
    for label, value in (
        ("Dataset Filename", report.job.filename),
        ("Job ID", report.job.job_id),
        ("Business Profile", report.job.profile_name),
        ("Metadata Schema", metadata_schema_name or "Not linked"),
        ("Validation Run ID", report.validation_run_id or "—"),
        ("Pipeline Run ID", report.pipeline_run_id or "—"),
        ("Validation Status", "Passed" if report.validation.is_valid else "Failed"),
        ("Data Quality Score", report.governance.score),
        ("Quality Band", report.governance.quality_band),
        ("Governance Decision", report.governance.decision_status),
        ("ETL Readiness", "Ready" if report.governance.etl_ready else "Not Ready"),
        ("Generated At (UTC)", report.generated_at.isoformat()),
    ):
        sheet.append((label, value))


def _write_findings_sheet(workbook: Workbook, report: ValidationReport) -> None:
    sheet = workbook.create_sheet("Findings")
    sheet.append(("Validator", "Rule", "Severity", "Column", "Message", "Affected Rows", "Remediation"))
    for finding in report.validation.findings:
        sheet.append((
            finding.validator, finding.rule_id, finding.severity, finding.column or "",
            finding.message, finding.affected_rows if finding.affected_rows is not None else "",
            finding.remediation or "",
        ))


def _write_metadata_sheet(workbook: Workbook, metadata_schema: MetadataSchema | None) -> None:
    sheet = workbook.create_sheet("Metadata")
    if metadata_schema is None:
        sheet.append(("Metadata schema is not available for this dataset.",))
        return
    sheet.append((
        "Column", "Data Type", "Role", "Required", "Nullable",
        "Business Category", "Aliases", "Description", "Key Column",
    ))
    key_columns = set(metadata_schema.key_columns)
    for column in metadata_schema.columns:
        sheet.append((
            column.name, column.data_type, column.role.value,
            "Yes" if column.required else "No", "Yes" if column.nullable else "No",
            column.business_category or "", ", ".join(column.aliases), column.description or "",
            "Yes" if column.name in key_columns else "No",
        ))
