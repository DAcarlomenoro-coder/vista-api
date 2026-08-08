"""Dataset upload endpoints -- thin translation layer over
ingestion.file_loader.DatasetFileLoader. No CSV parsing, size bound, or
extension rule is reimplemented here; see vista_api/adapters/datasets.py for
the imported Desktop functions each endpoint calls.
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile

from vista_api.adapters import datasets as domain
from vista_api.config import get_settings
from vista_api.deps import get_current_session
from vista_api.dto.datasets import DatasetListResponse, DatasetMetadataDTO, UploadedDatasetDTO
from vista_api.session_manager import SessionRecord

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.post("/upload", response_model=UploadedDatasetDTO)
async def upload_dataset(file: UploadFile, session: SessionRecord = Depends(get_current_session)) -> UploadedDatasetDTO:
    settings = get_settings()
    allowed = settings.allowed_dataset_extensions
    extension = Path(file.filename or "").suffix.lower()
    if extension not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{extension or 'none'}'. Allowed types: {', '.join(allowed)}.")

    max_bytes = settings.max_dataset_upload_mb * 1024 * 1024
    content = await file.read(max_bytes + 1)  # bounded read: reject an oversized upload before any parsing
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"'{file.filename}' exceeds the maximum upload size of {settings.max_dataset_upload_mb} MB.")

    try:
        loaded = domain.load_dataset(content, file.filename or "dataset.csv")
    except domain.UnsupportedFileError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (domain.FileSizeLimitError, domain.EmptyFileError) as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except domain.DatasetReadError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    dataset_id = str(uuid4())
    session.uploaded_datasets[dataset_id] = loaded
    return domain.loaded_dataset_to_dto(dataset_id, loaded)


@router.get("", response_model=DatasetListResponse)
def list_datasets(session: SessionRecord = Depends(get_current_session)) -> DatasetListResponse:
    return DatasetListResponse(
        datasets=[
            domain.dataset_metadata_to_dto(dataset_id, loaded.metadata)
            for dataset_id, loaded in session.uploaded_datasets.items()
        ]
    )


@router.get("/{dataset_id}", response_model=DatasetMetadataDTO)
def get_dataset(dataset_id: str, session: SessionRecord = Depends(get_current_session)) -> DatasetMetadataDTO:
    loaded = domain.get_uploaded_dataset(session, dataset_id)
    if loaded is None:
        raise HTTPException(status_code=404, detail=f"No uploaded dataset with id '{dataset_id}' exists in this session.")
    return domain.dataset_metadata_to_dto(dataset_id, loaded.metadata)
