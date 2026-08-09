"""Domain exceptions for safe source-file inspection."""


class IngestionError(Exception):
    """Base exception for expected ingestion failures."""


class UnsupportedFileError(IngestionError):
    """Raised when a source file extension is not permitted."""


class FileSizeLimitError(IngestionError):
    """Raised when a source file exceeds the configured size limit."""


class EmptyFileError(IngestionError):
    """Raised when a source file contains no bytes."""


class DatasetReadError(IngestionError):
    """Raised when a source dataset cannot be parsed safely."""


class ReferenceDataError(IngestionError):
    """Raised when a named reference dataset cannot be resolved or loaded."""
