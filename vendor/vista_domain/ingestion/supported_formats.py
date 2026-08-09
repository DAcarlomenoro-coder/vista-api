"""File format classification for the upload workflow."""

from __future__ import annotations

from pathlib import Path

from ingestion.exceptions import UnsupportedFileError


CSV_EXTENSION = ".csv"
EXCEL_EXTENSIONS = frozenset({".xlsx", ".xlsm"})


def get_supported_extension(path: Path, allowed_extensions: tuple[str, ...]) -> str:
    """Return a permitted normalized suffix or raise a domain exception."""
    extension = path.suffix.lower()
    normalized_allowed = {item.lower() for item in allowed_extensions}
    if extension not in normalized_allowed:
        allowed = ", ".join(sorted(normalized_allowed))
        raise UnsupportedFileError(f"Unsupported file type '{extension or 'none'}'. Allowed types: {allowed}.")
    return extension


def is_excel_file(extension: str) -> bool:
    """Return whether the normalized extension denotes a supported Excel workbook."""
    return extension.lower() in EXCEL_EXTENSIONS
