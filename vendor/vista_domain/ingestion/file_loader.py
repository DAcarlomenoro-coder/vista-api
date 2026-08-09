"""Read-only file loader that produces dataset metadata and a bounded preview."""

from __future__ import annotations

import logging
from zipfile import BadZipFile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from app.config_loader import ApplicationSettings
from ingestion.exceptions import DatasetReadError
from ingestion.metadata_reader import inspect_file
from ingestion.supported_formats import CSV_EXTENSION, get_supported_extension, is_excel_file
from models.dataset_metadata import DatasetMetadata


@dataclass(frozen=True, slots=True)
class DatasetLoadResult:
    """One dataset inspection result, including only a bounded preview frame."""

    metadata: DatasetMetadata
    dataset: pd.DataFrame
    preview: pd.DataFrame
    worksheets: tuple[str, ...]


class DatasetFileLoader:
    """Coordinates safe, non-mutating CSV and Excel inspection."""

    def __init__(self, settings: ApplicationSettings) -> None:
        self._settings = settings
        self._logger = logging.getLogger(__name__)

    def load(self, source_path: Path, worksheet_name: str | None = None) -> DatasetLoadResult:
        """Load metadata and the configured number of preview rows for one source."""
        source_path = source_path.expanduser().resolve()
        extension = get_supported_extension(source_path, self._settings.allowed_file_extensions)
        file_size, modified_at = inspect_file(source_path, self._settings.maximum_upload_size_mb)
        if extension == CSV_EXTENSION:
            result = self._load_csv(source_path, extension, file_size, modified_at)
        elif is_excel_file(extension):
            result = self._load_excel(source_path, extension, file_size, modified_at, worksheet_name)
        else:  # Defensive guard for a future configured extension.
            raise DatasetReadError(f"No reader has been configured for '{extension}'.")
        metadata = result.metadata
        self._logger.info(
            "Dataset loaded: filename=%s extension=%s size_bytes=%s rows=%s columns=%s worksheet=%s outcome=success",
            metadata.filename, metadata.extension, metadata.file_size_bytes, metadata.row_count,
            metadata.column_count, metadata.worksheet_name,
        )
        return result

    def _load_csv(self, path: Path, extension: str, size: int, modified_at: datetime) -> DatasetLoadResult:
        errors: list[str] = []
        for encoding in ("utf-8", *self._settings.csv_encoding_fallbacks):
            try:
                frame = pd.read_csv(path, encoding=encoding, on_bad_lines="error")
                return self._build_result(path, extension, size, modified_at, frame, None, encoding, ())
            except (UnicodeDecodeError, pd.errors.ParserError, ValueError) as error:
                errors.append(f"{encoding}: {error}")
        raise DatasetReadError(
            f"Unable to parse CSV '{path.name}' using the configured encodings. "
            "Correct the file encoding or malformed rows and try again."
        )

    def _load_excel(
        self, path: Path, extension: str, size: int, modified_at: datetime, worksheet_name: str | None
    ) -> DatasetLoadResult:
        try:
            workbook = pd.ExcelFile(path, engine="openpyxl")
            worksheets = tuple(workbook.sheet_names)
            if not worksheets:
                raise DatasetReadError(f"Workbook contains no worksheets: {path.name}")
            selected_worksheet = worksheet_name or worksheets[0]
            if selected_worksheet not in worksheets:
                raise DatasetReadError(f"Worksheet '{selected_worksheet}' was not found in '{path.name}'.")
            frame = pd.read_excel(workbook, sheet_name=selected_worksheet)
        except DatasetReadError:
            raise
        except (OSError, ValueError, KeyError, ImportError, BadZipFile) as error:
            raise DatasetReadError(f"Unable to read Excel workbook '{path.name}'.") from error
        return self._build_result(path, extension, size, modified_at, frame, selected_worksheet, None, worksheets)

    def _build_result(
        self, path: Path, extension: str, size: int, modified_at: datetime, frame: pd.DataFrame,
        worksheet_name: str | None, encoding: str | None, worksheets: tuple[str, ...],
    ) -> DatasetLoadResult:
        """Construct typed metadata and cap the rendered preview only."""
        metadata = DatasetMetadata(
            source_path=path,
            filename=path.name,
            extension=extension,
            file_size_bytes=size,
            modified_at=modified_at,
            worksheet_name=worksheet_name,
            encoding=encoding,
            row_count=len(frame.index),
            column_count=len(frame.columns),
            column_names=tuple(str(column) for column in frame.columns),
            loaded_at=datetime.now(timezone.utc),
        )
        return DatasetLoadResult(metadata, frame, frame.head(self._settings.preview_row_limit), worksheets)
