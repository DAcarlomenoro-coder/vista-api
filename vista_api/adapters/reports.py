"""Report domain adapter: reuses
ProcessingService.export_validation_report() verbatim -- the export format,
filename convention, and report contents are all Desktop's; nothing here
reimplements report generation.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from vista_api.desktop_bootstrap import ensure_desktop_domain_importable

ensure_desktop_domain_importable()  # must run before the Desktop imports below

from reporting.etl_workbook_exporter import ETLReadyExportNotAllowedError  # noqa: E402
from services.processing_service import (  # noqa: E402
    NoValidationOutcomeToExportError,
    ProcessingService,
    ReportExportError,
    UnsupportedExportFormatError,
)

from vista_api.adapters.validation import NoActiveJobError, NoValidationOutcomeError, get_current_outcome
from vista_api.dto.reports import ReportAvailabilityDTO

_MEDIA_TYPES = {"json": "application/json", "csv": "text/csv"}
_AVAILABLE_FORMATS = ["json", "csv"]
_XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def get_current_report(service: ProcessingService) -> ReportAvailabilityDTO:
    try:
        outcome = get_current_outcome(service)
    except (NoActiveJobError, NoValidationOutcomeError):
        return ReportAvailabilityDTO(has_validation=False)
    return ReportAvailabilityDTO(has_validation=True, outcome=outcome, available_formats=list(_AVAILABLE_FORMATS))


def export_report(service: ProcessingService, export_format: str) -> tuple[str, str, str]:
    """Returns (content, filename, media_type). Writes to a request-scoped
    temp directory (mirrors write_temp_json's existing pattern), reads it
    back, then deletes it -- no permanent file is ever created. filename is
    the leaf name only (Desktop's own validation_report_{job_id}_{ts}.{fmt}
    convention); the temp directory itself is never exposed to the caller."""
    temp_dir = Path(tempfile.mkdtemp())
    try:
        path = service.export_validation_report(export_format, temp_dir)
        content = path.read_text(encoding="utf-8")
        filename = path.name
    finally:
        for child in temp_dir.iterdir():
            child.unlink(missing_ok=True)
        temp_dir.rmdir()
    return content, filename, _MEDIA_TYPES[export_format]


def export_etl_workbook(service: ProcessingService) -> tuple[bytes, str, str]:
    """Returns (content, filename, media_type) for the ETL-ready XLSX
    handoff workbook. Same request-scoped temp-directory pattern as
    export_report -- no permanent file is ever created. Raises
    ETLReadyExportNotAllowedError when the current outcome is not ETL
    Ready; the router maps that to a clear, non-500 client error."""
    temp_dir = Path(tempfile.mkdtemp())
    try:
        path = service.export_etl_ready_dataset(temp_dir)
        content = path.read_bytes()
        filename = path.name
    finally:
        for child in temp_dir.iterdir():
            child.unlink(missing_ok=True)
        temp_dir.rmdir()
    return content, filename, _XLSX_MEDIA_TYPE


__all__ = [
    "ETLReadyExportNotAllowedError",
    "NoValidationOutcomeToExportError",
    "ReportExportError",
    "UnsupportedExportFormatError",
    "export_etl_workbook",
    "export_report",
    "get_current_report",
]
