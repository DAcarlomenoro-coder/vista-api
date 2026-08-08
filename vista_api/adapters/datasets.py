"""Dataset domain adapter: constructs/reuses the exact Desktop ingestion
objects and translates between them and this API's DTOs. CSV parsing, the
size bound, and the extension check are all performed inside the imported
DatasetFileLoader/inspect_file/get_supported_extension -- nothing here
reimplements them.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import replace
from pathlib import Path

from vista_api.desktop_bootstrap import ensure_desktop_domain_importable

ensure_desktop_domain_importable()  # must run before the Desktop imports below

from app.config_loader import ApplicationSettings  # noqa: E402
from ingestion.exceptions import DatasetReadError, EmptyFileError, FileSizeLimitError, UnsupportedFileError  # noqa: E402
from ingestion.file_loader import DatasetFileLoader, DatasetLoadResult  # noqa: E402
from models.dataset_metadata import DatasetMetadata  # noqa: E402

from vista_api.config import get_settings
from vista_api.dto.datasets import DatasetMetadataDTO, UploadedDatasetDTO
from vista_api.session_manager import SessionRecord

_shared_dataset_loader: DatasetFileLoader | None = None


def _build_dataset_settings() -> ApplicationSettings:
    """A minimal ApplicationSettings for DatasetFileLoader's own use only
    (allowed_file_extensions, maximum_upload_size_mb, csv_encoding_fallbacks,
    preview_row_limit). Every other field on this frozen dataclass is
    required but structurally unused by DatasetFileLoader -- filled with a
    placeholder temp directory rather than by reading Desktop's own
    config/app_settings.json, so this API never depends on that file's
    contents (mirrors how get_shared_metadata_loader/get_shared_profile_loader
    already construct their Desktop objects directly, not via
    load_application_settings())."""
    settings = get_settings()
    placeholder = Path(tempfile.gettempdir())
    return ApplicationSettings(
        project_folder=placeholder, warehouse_folder=placeholder, output_folder=placeholder,
        log_folder=placeholder, powerbi_folder=placeholder, business_profile_folder=placeholder,
        metadata_folder=placeholder,
        preview_row_limit=settings.dataset_preview_row_limit,
        maximum_upload_size_mb=settings.max_dataset_upload_mb,
        allowed_file_extensions=settings.allowed_dataset_extensions,
        csv_encoding_fallbacks=settings.dataset_csv_encoding_fallbacks,
        default_business_profile="", activity_log_visible_limit=1, workflow_stages=(),
        powerbi_pbix_path=None, powerbi_shared_output_path=None, parallels_shared_folder_path=None,
        powerbi_launch_enabled=False, governance={}, reference_data_folder=None,
    )


def get_dataset_loader() -> DatasetFileLoader:
    """DatasetFileLoader is stateless and read-only -- one shared instance
    for every session, same pattern as the shared metadata/profile loaders."""
    global _shared_dataset_loader
    if _shared_dataset_loader is None:
        _shared_dataset_loader = DatasetFileLoader(_build_dataset_settings())
    return _shared_dataset_loader


def load_dataset(content: bytes, filename: str) -> DatasetLoadResult:
    """Write uploaded bytes to a request-scoped temp file (preserving the
    original suffix, since extension validation inspects it) so the existing
    DatasetFileLoader.load() can read it exactly as Desktop does from a real
    path, then delete it -- mirrors write_temp_json's existing pattern.
    Raises the same UnsupportedFileError/FileSizeLimitError/EmptyFileError/
    DatasetReadError Desktop already raises; the router maps them to HTTP.

    DatasetMetadata.filename is derived from the temp path's own random
    name (correct for Desktop's real-file-on-disk use case, meaningless
    here) -- corrected via dataclasses.replace to the caller's original
    filename before this result is ever stored or returned, so every
    downstream DTO (datasets and, later, jobs) shows the real filename."""
    suffix = Path(filename).suffix
    handle = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    try:
        handle.write(content)
        handle.close()
        temp_path = Path(handle.name)
        try:
            loaded = get_dataset_loader().load(temp_path)
        finally:
            temp_path.unlink(missing_ok=True)
    finally:
        if not handle.closed:
            handle.close()
    return replace(loaded, metadata=replace(loaded.metadata, filename=filename))


def dataset_metadata_to_dto(dataset_id: str, metadata: DatasetMetadata) -> DatasetMetadataDTO:
    return DatasetMetadataDTO(
        dataset_id=dataset_id, filename=metadata.filename, extension=metadata.extension,
        file_size_bytes=metadata.file_size_bytes, modified_at=metadata.modified_at,
        worksheet_name=metadata.worksheet_name, encoding=metadata.encoding,
        row_count=metadata.row_count, column_count=metadata.column_count,
        column_names=list(metadata.column_names), loaded_at=metadata.loaded_at,
    )


def loaded_dataset_to_dto(dataset_id: str, loaded: DatasetLoadResult) -> UploadedDatasetDTO:
    # json.loads(...to_json(...)) is pandas' own NaN/NaT/numpy-safe JSON
    # conversion -- never a hand-written per-cell coercion.
    preview = json.loads(loaded.preview.to_json(orient="records", date_format="iso"))
    return UploadedDatasetDTO(metadata=dataset_metadata_to_dto(dataset_id, loaded.metadata), preview=preview)


def get_uploaded_dataset(session: SessionRecord, dataset_id: str) -> DatasetLoadResult | None:
    return session.uploaded_datasets.get(dataset_id)


__all__ = [
    "DatasetReadError",
    "EmptyFileError",
    "FileSizeLimitError",
    "UnsupportedFileError",
    "dataset_metadata_to_dto",
    "get_dataset_loader",
    "get_uploaded_dataset",
    "load_dataset",
    "loaded_dataset_to_dto",
]
