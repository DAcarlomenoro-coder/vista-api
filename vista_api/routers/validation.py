"""Validation execution endpoints -- thin translation layer over
services.processing_service.ProcessingService.run_validation() (which itself
delegates to validation/ and governance/) and the existing SessionState
active-job/validation-state operations. No validation, scoring, governance,
or pipeline rule is reimplemented here; see vista_api/adapters/validation.py.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException

from vista_api.adapters import jobs as jobs_domain
from vista_api.adapters import validation as domain
from vista_api.deps import get_current_session
from vista_api.dto.jobs import ActiveJobResponse
from vista_api.dto.validation import ValidationOutcomeDTO
from vista_api.session_manager import SessionRecord

logger = logging.getLogger("vista_api")

router = APIRouter(prefix="/validation", tags=["validation"])


@router.post("/run", response_model=ValidationOutcomeDTO)
def run_validation(session: SessionRecord = Depends(get_current_session)) -> ValidationOutcomeDTO:
    service = jobs_domain.get_processing_service(session)
    try:
        return domain.run_validation(service)
    except domain.NoActiveJobError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except Exception as error:  # noqa: BLE001 -- Architectural Invariant 007: a business rejection is
        # never an exception; only a real execution fault reaches here, and it must never leak its
        # raw text/stack trace to the client. Logged server-side (never in the response) so a real
        # infrastructure fault is diagnosable instead of surfacing only as an unattributed 500 in
        # the access log.
        logger.exception("Validation run failed with an unhandled exception.")
        raise HTTPException(status_code=500, detail="Validation could not be completed.") from error


@router.get("/current", response_model=ValidationOutcomeDTO)
def get_current_validation(session: SessionRecord = Depends(get_current_session)) -> ValidationOutcomeDTO:
    service = jobs_domain.get_processing_service(session)
    try:
        return domain.get_current_outcome(service)
    except (domain.NoActiveJobError, domain.NoValidationOutcomeError) as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.post("/reset", response_model=ActiveJobResponse)
def reset_validation(session: SessionRecord = Depends(get_current_session)) -> ActiveJobResponse:
    service = jobs_domain.get_processing_service(session)
    try:
        domain.reset_validation(service)
    except domain.NoActiveJobError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return jobs_domain.active_job_response(service)
