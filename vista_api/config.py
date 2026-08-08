"""Application configuration, loaded once and shared via dependency injection."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Every field can be overridden by an environment
    variable of the same name (case-insensitive) or a local .env file.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"

    # Absolute path to the sibling VISTA Desktop (ESIP) project root, whose
    # domain packages (metadata/, profiles/, validation/, governance/,
    # pipeline/, models/, reporting/, ingestion/, services/) this API reuses
    # unchanged. Defaults to the sibling directory this scaffold was created
    # next to; override via VISTA_DESKTOP_PATH for other environments.
    vista_desktop_path: Path = (
        Path(__file__).resolve().parents[2] / "enterprise-sales-intelligence-platform-esip-you"
    )

    # Comma-separated list is provided via env/'].env as a single string and
    # split in api_cors_origins_list(); kept as a plain list here for the
    # common case of setting it directly in code/tests.
    cors_allow_origins: list[str] = ["http://localhost:3000"]

    session_ttl_seconds: int = 60 * 60  # 1 hour idle timeout for the demo session store

    session_header_name: str = "X-VISTA-Session-Id"

    # WEB-007: CSV-only dataset upload bound. Enforced both here (before any
    # byte is written to a temp file) and inside the ApplicationSettings this
    # API constructs for DatasetFileLoader (defense in depth, same number).
    max_dataset_upload_mb: int = 10
    dataset_preview_row_limit: int = 10
    dataset_csv_encoding_fallbacks: tuple[str, ...] = ("utf-8-sig", "latin-1")
    allowed_dataset_extensions: tuple[str, ...] = (".csv",)


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide Settings instance (cached: constructed once)."""
    return Settings()
