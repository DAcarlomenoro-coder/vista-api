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


__all__ = [
    "NoValidationOutcomeToExportError",
    "ReportExportError",
    "UnsupportedExportFormatError",
    "export_report",
    "get_current_report",
]
