"""Serialize a ValidationReport's findings to CSV.

CSV exports findings only -- no metadata header block, no job/governance/
pipeline sections. Column order is fixed: validator, rule_id, severity,
column, message, affected_rows, remediation.
"""

from __future__ import annotations

import csv
import io

from reporting.report_model import ValidationReport

COLUMNS = ("validator", "rule_id", "severity", "column", "message", "affected_rows", "remediation")


def to_csv(report: ValidationReport) -> str:
    """Return only the findings table as CSV text."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    for finding in report.validation.findings:
        writer.writerow((
            finding.validator,
            finding.rule_id,
            finding.severity,
            finding.column or "",
            finding.message,
            finding.affected_rows if finding.affected_rows is not None else "",
            finding.remediation or "",
        ))
    return buffer.getvalue()
