"""Read filesystem metadata without changing source files."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from ingestion.exceptions import DatasetReadError, EmptyFileError, FileSizeLimitError


def inspect_file(path: Path, maximum_upload_size_mb: int) -> tuple[int, datetime]:
    """Validate source accessibility and return its size and modification time."""
    try:
        file_stats = path.stat()
    except OSError as error:
        raise DatasetReadError(f"The selected file cannot be read: {path.name}") from error
    if not path.is_file():
        raise DatasetReadError(f"The selected path is not a file: {path.name}")
    if file_stats.st_size == 0:
        raise EmptyFileError(f"The selected file is empty: {path.name}")
    maximum_bytes = maximum_upload_size_mb * 1024 * 1024
    if file_stats.st_size > maximum_bytes:
        raise FileSizeLimitError(
            f"'{path.name}' is {file_stats.st_size / 1024 / 1024:.1f} MB; the configured limit is "
            f"{maximum_upload_size_mb} MB."
        )
    return file_stats.st_size, datetime.fromtimestamp(file_stats.st_mtime).astimezone()
