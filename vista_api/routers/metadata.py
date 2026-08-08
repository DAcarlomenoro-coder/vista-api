"""Metadata schema endpoints.

Every endpoint is a thin translation layer: it resolves the caller's
session, calls the existing Desktop metadata objects/ProcessingService
methods exactly as Desktop does, converts the result to a DTO, and returns
it. No validation, size, collision, or column-count rule is reimplemented
here -- see app/adapters/metadata.py for the imported Desktop functions
each endpoint calls.
"""

from __future__ import annotations

import os
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response

from vista_api.adapters import metadata as domain
from vista_api.deps import get_current_session
from vista_api.dto.metadata import (
    ColumnDraftRequest,
    MetadataSchemaDTO,
    SchemaDraftDTO,
    SchemaDraftPatchRequest,
    SchemaListResponse,
)
from vista_api.session_manager import SessionRecord

router = APIRouter(prefix="/metadata", tags=["metadata"])


def _get_draft(session: SessionRecord, draft_id: str) -> domain.SchemaDraft:
    draft = session.metadata_drafts.get(draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail=f"No draft with id '{draft_id}' exists in this session.")
    return draft


@router.get("/schemas", response_model=SchemaListResponse)
def list_schemas(session: SessionRecord = Depends(get_current_session)) -> SchemaListResponse:
    service = domain.get_metadata_service(session)
    return SchemaListResponse(schemas=domain.list_available_schema_names(service))


@router.get("/schemas/{name}", response_model=MetadataSchemaDTO)
def get_schema(name: str, session: SessionRecord = Depends(get_current_session)) -> MetadataSchemaDTO:
    service = domain.get_metadata_service(session)
    try:
        schema = domain.resolve_schema(service, name)
    except domain.MetadataError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return domain.schema_to_dto(schema)


@router.post("/import", response_model=MetadataSchemaDTO)
async def import_schema(file: UploadFile, session: SessionRecord = Depends(get_current_session)) -> MetadataSchemaDTO:
    if not (file.filename or "").lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="Only .json metadata templates are accepted.")

    content = await file.read(domain.MAX_IMPORT_BYTES + 1)  # bounded read: never buffer/write an unbounded upload
    if len(content) > domain.MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail=f"'{file.filename}' exceeds the maximum import size of {domain.MAX_IMPORT_BYTES} bytes.")

    service = domain.get_metadata_service(session)
    temp_path = domain.write_temp_json(content)
    try:
        schema = service.import_metadata_template(temp_path)
    except domain.MetadataTemplateTooLargeError as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except domain.MetadataTemplateTooManyColumnsError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except domain.MetadataTemplateNameCollisionError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except domain.MetadataError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    finally:
        os.unlink(temp_path)  # request-scoped temp file, never left behind
    return domain.schema_to_dto(schema)


@router.post("/drafts", response_model=SchemaDraftDTO)
def create_draft(session: SessionRecord = Depends(get_current_session)) -> SchemaDraftDTO:
    draft_id = str(uuid4())
    draft = domain.SchemaDraft()
    session.metadata_drafts[draft_id] = draft
    return domain.draft_to_dto(draft_id, draft)


@router.post("/drafts/from-schema/{name}", response_model=SchemaDraftDTO)
def create_draft_from_schema(name: str, session: SessionRecord = Depends(get_current_session)) -> SchemaDraftDTO:
    service = domain.get_metadata_service(session)
    try:
        schema = domain.resolve_schema(service, name)
    except domain.MetadataError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    draft_id = str(uuid4())
    draft = domain.SchemaDraft.from_schema(schema)
    session.metadata_drafts[draft_id] = draft
    return domain.draft_to_dto(draft_id, draft)


@router.get("/drafts/{draft_id}", response_model=SchemaDraftDTO)
def get_draft(draft_id: str, session: SessionRecord = Depends(get_current_session)) -> SchemaDraftDTO:
    draft = _get_draft(session, draft_id)
    return domain.draft_to_dto(draft_id, draft)


@router.patch("/drafts/{draft_id}", response_model=SchemaDraftDTO)
def patch_draft(draft_id: str, request: SchemaDraftPatchRequest, session: SessionRecord = Depends(get_current_session)) -> SchemaDraftDTO:
    draft = _get_draft(session, draft_id)
    if request.name is not None:
        draft.set_name(request.name)
    if request.version is not None:
        draft.set_version(request.version)
    if request.description is not None:
        draft.set_description(request.description)
    if request.key_columns is not None:
        draft.set_key_columns(request.key_columns)
    if request.expected_headers is not None:
        draft.set_expected_headers(request.expected_headers)
    return domain.draft_to_dto(draft_id, draft)


@router.post("/drafts/{draft_id}/columns", response_model=SchemaDraftDTO)
def add_column(draft_id: str, request: ColumnDraftRequest, session: SessionRecord = Depends(get_current_session)) -> SchemaDraftDTO:
    draft = _get_draft(session, draft_id)
    try:
        draft.add_column(domain.column_request_to_draft(request))
    except domain.SchemaDraftError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:  # invalid ColumnRole value
        raise HTTPException(status_code=400, detail=str(error)) from error
    return domain.draft_to_dto(draft_id, draft)


@router.put("/drafts/{draft_id}/columns/{column_name}", response_model=SchemaDraftDTO)
def update_column(
    draft_id: str, column_name: str, request: ColumnDraftRequest, session: SessionRecord = Depends(get_current_session)
) -> SchemaDraftDTO:
    draft = _get_draft(session, draft_id)
    try:
        draft.update_column(column_name, domain.column_request_to_draft(request))
    except domain.SchemaDraftError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return domain.draft_to_dto(draft_id, draft)


@router.delete("/drafts/{draft_id}/columns/{column_name}", response_model=SchemaDraftDTO)
def remove_column(draft_id: str, column_name: str, session: SessionRecord = Depends(get_current_session)) -> SchemaDraftDTO:
    draft = _get_draft(session, draft_id)
    try:
        draft.remove_column(column_name)
    except domain.SchemaDraftError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return domain.draft_to_dto(draft_id, draft)


@router.post("/drafts/{draft_id}/register", response_model=MetadataSchemaDTO)
def register_draft(draft_id: str, session: SessionRecord = Depends(get_current_session)) -> MetadataSchemaDTO:
    draft = _get_draft(session, draft_id)
    service = domain.get_metadata_service(session)
    try:
        schema = service.register_designed_schema(draft.build())
    except domain.MetadataTemplateTooManyColumnsError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except domain.MetadataTemplateNameCollisionError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except domain.MetadataError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return domain.schema_to_dto(schema)


@router.get("/drafts/{draft_id}/export")
def export_draft(draft_id: str, session: SessionRecord = Depends(get_current_session)) -> Response:
    draft = _get_draft(session, draft_id)
    content = domain.schema_to_json(draft.build())
    return Response(content=content, media_type="application/json")
