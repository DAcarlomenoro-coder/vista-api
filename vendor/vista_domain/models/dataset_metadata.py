"""Metadata describing a safely inspected source dataset."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True, slots=True)
class DatasetMetadata:
    """Non-sensitive metadata captured during source-file inspection."""

    source_path: Path
    filename: str
    extension: str
    file_size_bytes: int
    modified_at: datetime
    worksheet_name: str | None
    encoding: str | None
    row_count: int
    column_count: int
    column_names: tuple[str, ...]
    loaded_at: datetime
