"""Job endpoints -- thin translation layer over
services.processing_service.ProcessingService.create_job() and the existing
SessionState active-job read/clear operations. No job-creation logic is
reimplemented here; see vista_api/adapters/jobs.py.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from vista_api.adapters import datasets as datasets_domain
from vista_api.adapters import jobs as domain
from vista_api.deps import get_current_session
from vista_api.dto.jobs import ActiveJobResponse, CreateJobRequest
from vista_api.session_manager import SessionRecord

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=ActiveJobResponse)
def create_job(request: CreateJobRequest, session: SessionRecord = Depends(get_current_session)) -> ActiveJobResponse:
    loaded = datasets_domain.get_uploaded_dataset(session, request.dataset_id)
    if loaded is None:
        raise HTTPException(status_code=404, detail=f"No uploaded dataset with id '{request.dataset_id}' exists in this session.")

    service = domain.get_processing_service(session)
    try:
        profile = service.get_profile(request.profile_name)
    except domain.ProfileError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    service.create_job(loaded, profile)
    return domain.active_job_response(service)


@router.get("/active", response_model=ActiveJobResponse)
def get_active_job(session: SessionRecord = Depends(get_current_session)) -> ActiveJobResponse:
    service = domain.get_processing_service(session)
    return domain.active_job_response(service)


@router.delete("/active", response_model=ActiveJobResponse)
def clear_active_job(session: SessionRecord = Depends(get_current_session)) -> ActiveJobResponse:
    service = domain.get_processing_service(session)
    domain.clear_active_job(service)
    return domain.active_job_response(service)
