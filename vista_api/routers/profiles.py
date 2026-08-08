"""Validation profile endpoints.

Every endpoint is a thin translation layer: it resolves the caller's
session, calls the existing Desktop ProfileDraft/ProcessingService methods
exactly as Desktop does, converts the result to a DTO, and returns it. No
validation, size, collision, or structural rule is reimplemented here -- see
vista_api/adapters/profiles.py for the imported Desktop functions each
endpoint calls. No private ProcessingService attribute is accessed.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response

from vista_api.adapters import metadata as metadata_domain
from vista_api.adapters import profiles as domain
from vista_api.deps import get_current_session
from vista_api.dto.profiles import BusinessProfileDTO, ProfileDraftDTO, ProfileDraftPatchRequest, ProfileListResponse
from vista_api.session_manager import SessionRecord

router = APIRouter(prefix="/profiles", tags=["profiles"])


def _get_draft(session: SessionRecord, draft_id: str) -> domain.ProfileDraft:
    draft = session.profile_drafts.get(draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail=f"No profile draft with id '{draft_id}' exists in this session.")
    return draft


def _get_metadata_draft(session: SessionRecord, metadata_draft_id: str) -> metadata_domain.SchemaDraft:
    draft = session.metadata_drafts.get(metadata_draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail=f"No metadata draft with id '{metadata_draft_id}' exists in this session.")
    return draft


@router.get("", response_model=ProfileListResponse)
def list_profiles(session: SessionRecord = Depends(get_current_session)) -> ProfileListResponse:
    service = domain.get_profile_service(session)
    return ProfileListResponse(profiles=list(service.list_available_profiles()))


@router.get("/{name}", response_model=BusinessProfileDTO)
def get_profile(name: str, session: SessionRecord = Depends(get_current_session)) -> BusinessProfileDTO:
    service = domain.get_profile_service(session)
    try:
        profile = service.get_profile(name)
    except domain.ProfileError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return domain.profile_to_dto(profile)


@router.get("/{name}/export")
def export_profile(name: str, session: SessionRecord = Depends(get_current_session)) -> Response:
    """Session profile only (ProcessingService.export_profile() resolves
    exclusively from the session ProfileRegistry) -- no permanent
    filesystem write: content is written to a request-scoped temp file,
    read back, then deleted."""
    service = domain.get_profile_service(session)
    temp_dir = Path(tempfile.mkdtemp())
    temp_path = temp_dir / f"{uuid4()}.json"  # export_profile() creates this file itself
    try:
        service.export_profile(name, temp_path)
        content = temp_path.read_text(encoding="utf-8")
    except domain.ProfileError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except domain.UnsupportedProfileExportDestinationError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except domain.ProfileExportError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error
    finally:
        if temp_path.exists():
            os.unlink(temp_path)
        os.rmdir(temp_dir)
    return Response(content=content, media_type="application/json")


@router.post("/import", response_model=BusinessProfileDTO)
async def import_profile(file: UploadFile, session: SessionRecord = Depends(get_current_session)) -> BusinessProfileDTO:
    if not (file.filename or "").lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="Only .json business profiles are accepted.")

    content = await file.read(domain.MAX_IMPORT_BYTES + 1)  # bounded read: never buffer/write an unbounded upload
    if len(content) > domain.MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail=f"'{file.filename}' exceeds the maximum import size of {domain.MAX_IMPORT_BYTES} bytes.")

    service = domain.get_profile_service(session)
    temp_path = domain.write_temp_json(content)
    try:
        profile = service.import_profile(temp_path)
    except domain.ProfileImportTooLargeError as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except domain.ProfileImportNameCollisionError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except domain.ProfileImportInvalidError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except domain.ProfileError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    finally:
        os.unlink(temp_path)
    return domain.profile_to_dto(profile)


@router.post("/drafts", response_model=ProfileDraftDTO)
def create_draft(session: SessionRecord = Depends(get_current_session)) -> ProfileDraftDTO:
    draft_id = str(uuid4())
    draft = domain.ProfileDraft()
    session.profile_drafts[draft_id] = draft
    return domain.draft_to_dto(draft_id, draft)


@router.post("/drafts/from-profile/{name}", response_model=ProfileDraftDTO)
def create_draft_from_profile(name: str, session: SessionRecord = Depends(get_current_session)) -> ProfileDraftDTO:
    service = domain.get_profile_service(session)
    try:
        profile = service.get_profile(name)
    except domain.ProfileError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    draft_id = str(uuid4())
    draft = domain.ProfileDraft.from_profile(profile)
    session.profile_drafts[draft_id] = draft
    return domain.draft_to_dto(draft_id, draft)


@router.post("/drafts/from-metadata/{metadata_draft_id}", response_model=ProfileDraftDTO)
def create_draft_from_metadata(metadata_draft_id: str, session: SessionRecord = Depends(get_current_session)) -> ProfileDraftDTO:
    metadata_draft = _get_metadata_draft(session, metadata_draft_id)
    service = domain.get_profile_service(session)

    draft_id = str(uuid4())
    draft = domain.build_draft_from_metadata_schema(metadata_draft.build(), service)
    session.profile_drafts[draft_id] = draft
    return domain.draft_to_dto(draft_id, draft)


@router.get("/drafts/{draft_id}", response_model=ProfileDraftDTO)
def get_draft(draft_id: str, session: SessionRecord = Depends(get_current_session)) -> ProfileDraftDTO:
    draft = _get_draft(session, draft_id)
    return domain.draft_to_dto(draft_id, draft)


@router.patch("/drafts/{draft_id}", response_model=ProfileDraftDTO)
def patch_draft(draft_id: str, request: ProfileDraftPatchRequest, session: SessionRecord = Depends(get_current_session)) -> ProfileDraftDTO:
    draft = _get_draft(session, draft_id)
    try:
        domain.apply_patch(draft, request)
    except domain.ProfileDraftError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return domain.draft_to_dto(draft_id, draft)


@router.post("/drafts/{draft_id}/register", response_model=BusinessProfileDTO)
def register_draft(draft_id: str, session: SessionRecord = Depends(get_current_session)) -> BusinessProfileDTO:
    draft = _get_draft(session, draft_id)
    service = domain.get_profile_service(session)
    profile = service.register_profile(draft.build())
    return domain.profile_to_dto(profile)


@router.post("/drafts/{draft_id}/restore", response_model=ProfileDraftDTO)
def restore_draft(draft_id: str, session: SessionRecord = Depends(get_current_session)) -> ProfileDraftDTO:
    draft = _get_draft(session, draft_id)
    try:
        draft.restore()
    except domain.ProfileDraftError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return domain.draft_to_dto(draft_id, draft)
