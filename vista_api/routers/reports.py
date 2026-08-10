"""Report export endpoints -- thin translation layer over
services.processing_service.ProcessingService.export_validation_report()
(which itself delegates to reporting/). No report generation rule is
reimplemented here; see vista_api/adapters/reports.py.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from vista_api.adapters import jobs as jobs_domain
from vista_api.adapters import reports as domain
from vista_api.config import get_settings
from vista_api.deps import get_current_session
from vista_api.dto.reports import ReportAvailabilityDTO
from vista_api.session_manager import SessionRecord

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/current", response_model=ReportAvailabilityDTO)
def get_current_report(session: SessionRecord = Depends(get_current_session)) -> ReportAvailabilityDTO:
    service = jobs_domain.get_processing_service(session)
    return domain.get_current_report(service)


def _export(response: Response, session: SessionRecord, export_format: str) -> Response:
    service = jobs_domain.get_processing_service(session)
    try:
        content, filename, media_type = domain.export_report(service, export_format)
    except domain.NoValidationOutcomeToExportError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except domain.UnsupportedExportFormatError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except domain.ReportExportError as error:
        raise HTTPException(status_code=500, detail="The report could not be exported.") from error
    result = Response(content=content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    # get_current_session mutated the injected `response`, not this one --
    # returning our own Response bypasses FastAPI's normal header merge, so
    # the session header must be copied over explicitly or it is silently
    # dropped (a caller's first-ever request landing here would never
    # receive a session id otherwise).
    header_name = get_settings().session_header_name
    result.headers[header_name] = response.headers[header_name]
    return result


@router.post("/export/json")
def export_report_json(response: Response, session: SessionRecord = Depends(get_current_session)) -> Response:
    return _export(response, session, "json")


@router.post("/export/csv")
def export_report_csv(response: Response, session: SessionRecord = Depends(get_current_session)) -> Response:
    return _export(response, session, "csv")


@router.post("/export/xlsx")
def export_etl_ready_workbook(response: Response, session: SessionRecord = Depends(get_current_session)) -> Response:
    """The ETL-ready handoff workbook: the exact validated dataset plus its
    governance/validation summary and metadata context. Only available when
    the current outcome is ETL Ready -- see domain.export_etl_workbook /
    ProcessingService.export_etl_ready_dataset."""
    service = jobs_domain.get_processing_service(session)
    try:
        content, filename, media_type = domain.export_etl_workbook(service)
    except domain.NoValidationOutcomeToExportError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except domain.ETLReadyExportNotAllowedError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except domain.ReportExportError as error:
        raise HTTPException(status_code=500, detail="The ETL-ready workbook could not be exported.") from error
    result = Response(content=content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    header_name = get_settings().session_header_name
    result.headers[header_name] = response.headers[header_name]
    return result
