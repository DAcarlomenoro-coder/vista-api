"""Dataset DTOs -- mirror models.dataset_metadata.DatasetMetadata field-for-
field, minus source_path (never exposed to a browser client) plus a
server-assigned dataset_id so a caller can address an uploaded dataset
across requests, the same pattern metadata/profile drafts already use.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class DatasetMetadataDTO(BaseModel):
    dataset_id: str
    filename: str
    extension: str
    file_size_bytes: int
    modified_at: datetime
    worksheet_name: str | None = None
    encoding: str | None = None
    row_count: int
    column_count: int
    column_names: list[str] = Field(default_factory=list)
    loaded_at: datetime


class UploadedDatasetDTO(BaseModel):
    metadata: DatasetMetadataDTO
    # Bounded preview only (see vista_api/config.py: dataset_preview_row_limit),
    # JSON-safe (NaN/NaT/numpy types already normalized by the adapter).
    preview: list[dict] = Field(default_factory=list)


class DatasetListResponse(BaseModel):
    datasets: list[DatasetMetadataDTO] = Field(default_factory=list)
