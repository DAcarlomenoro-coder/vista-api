"""Configuration loading and validation for ESIP."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping


class ConfigurationError(ValueError):
    """Raised when ESIP configuration cannot be loaded safely."""


@dataclass(frozen=True, slots=True)
class ApplicationSettings:
    """Resolved application folders sourced from ``config/app_settings.json``."""

    project_folder: Path
    warehouse_folder: Path
    output_folder: Path
    log_folder: Path
    powerbi_folder: Path
    business_profile_folder: Path
    metadata_folder: Path
    preview_row_limit: int
    maximum_upload_size_mb: int
    allowed_file_extensions: tuple[str, ...]
    csv_encoding_fallbacks: tuple[str, ...]
    default_business_profile: str
    activity_log_visible_limit: int
    workflow_stages: tuple[str, ...]
    powerbi_pbix_path: Path | None
    powerbi_shared_output_path: Path | None
    parallels_shared_folder_path: Path | None
    powerbi_launch_enabled: bool
    governance: Mapping[str, object]
    reference_data_folder: Path | None


_REQUIRED_SETTINGS = (
    "project_folder",
    "warehouse_folder",
    "output_folder",
    "log_folder",
    "powerbi_folder",
    "business_profile_folder",
    "metadata_folder",
    "preview_row_limit",
    "maximum_upload_size_mb",
    "allowed_file_extensions",
    "csv_encoding_fallbacks",
    "default_business_profile",
    "activity_log_visible_limit",
    "workflow_stages",
    "powerbi_pbix_path",
    "powerbi_shared_output_path",
    "parallels_shared_folder_path",
    "powerbi_launch_enabled",
    "governance",
    "reference_data_folder",
)

_REQUIRED_GOVERNANCE_KEYS = (
    "warning_base_penalty",
    "error_base_penalty",
    "critical_error_penalty",
    "affected_row_weight",
    "minimum_score_after_critical_error",
    "excellent_score_threshold",
    "good_score_threshold",
    "review_score_threshold",
    "poor_score_threshold",
    "score_version",
    "minimum_approval_score",
    "allow_approval_with_warnings",
    "maximum_warning_count",
    "manual_review_minimum_score",
)


def load_application_settings(project_root: Path) -> ApplicationSettings:
    """Load settings and resolve configured paths relative to the project root.

    The JSON file intentionally stores portable relative paths rather than
    machine-specific paths.
    """
    config_path = project_root / "config" / "app_settings.json"
    try:
        with config_path.open(encoding="utf-8") as settings_file:
            raw_settings: dict[str, Any] = json.load(settings_file)
    except FileNotFoundError as error:
        raise ConfigurationError(f"Configuration file is missing: {config_path}") from error
    except json.JSONDecodeError as error:
        raise ConfigurationError(f"Configuration file is invalid JSON: {config_path}") from error

    missing = [key for key in _REQUIRED_SETTINGS if key not in raw_settings]
    if missing:
        raise ConfigurationError(f"Missing required settings: {', '.join(missing)}")

    def resolve_path(value: str) -> Path:
        candidate = Path(value)
        return candidate if candidate.is_absolute() else (project_root / candidate).resolve()

    settings = ApplicationSettings(
        project_folder=resolve_path(raw_settings["project_folder"]),
        warehouse_folder=resolve_path(raw_settings["warehouse_folder"]),
        output_folder=resolve_path(raw_settings["output_folder"]),
        log_folder=resolve_path(raw_settings["log_folder"]),
        powerbi_folder=resolve_path(raw_settings["powerbi_folder"]),
        business_profile_folder=resolve_path(raw_settings["business_profile_folder"]),
        metadata_folder=resolve_path(raw_settings["metadata_folder"]),
        preview_row_limit=_positive_integer(raw_settings["preview_row_limit"], "preview_row_limit"),
        maximum_upload_size_mb=_positive_integer(
            raw_settings["maximum_upload_size_mb"], "maximum_upload_size_mb"
        ),
        allowed_file_extensions=tuple(str(value).lower() for value in raw_settings["allowed_file_extensions"]),
        csv_encoding_fallbacks=tuple(str(value) for value in raw_settings["csv_encoding_fallbacks"]),
        default_business_profile=str(raw_settings["default_business_profile"]),
        activity_log_visible_limit=_positive_integer(raw_settings["activity_log_visible_limit"], "activity_log_visible_limit"),
        workflow_stages=tuple(str(value) for value in raw_settings["workflow_stages"]),
        powerbi_pbix_path=_optional_path(raw_settings["powerbi_pbix_path"], project_root),
        powerbi_shared_output_path=_optional_path(raw_settings["powerbi_shared_output_path"], project_root),
        parallels_shared_folder_path=_optional_path(raw_settings["parallels_shared_folder_path"], project_root),
        powerbi_launch_enabled=_boolean(raw_settings["powerbi_launch_enabled"], "powerbi_launch_enabled"),
        governance=_governance_settings(raw_settings["governance"]),
        reference_data_folder=_optional_path(raw_settings["reference_data_folder"], project_root),
    )
    _ensure_runtime_folders(settings)
    return settings


def _governance_settings(value: Any) -> Mapping[str, object]:
    """Validate the governance policy block; never invent missing values."""
    if not isinstance(value, dict):
        raise ConfigurationError("governance settings must be a JSON object")
    missing = [key for key in _REQUIRED_GOVERNANCE_KEYS if key not in value]
    if missing:
        raise ConfigurationError(f"Missing required governance settings: {', '.join(missing)}")
    if not isinstance(value["allow_approval_with_warnings"], bool):
        raise ConfigurationError("governance.allow_approval_with_warnings must be a boolean")
    numeric_keys = tuple(key for key in _REQUIRED_GOVERNANCE_KEYS if key not in ("score_version", "allow_approval_with_warnings"))
    malformed = [key for key in numeric_keys if not isinstance(value[key], (int, float)) or isinstance(value[key], bool)]
    if malformed:
        raise ConfigurationError(f"Malformed governance settings (must be numeric): {', '.join(malformed)}")
    if not isinstance(value["score_version"], str) or not value["score_version"].strip():
        raise ConfigurationError("governance.score_version must be a non-empty string")
    return MappingProxyType(dict(value))


def _positive_integer(value: Any, setting_name: str) -> int:
    """Validate an integer setting that must be greater than zero."""
    if not isinstance(value, int) or value <= 0:
        raise ConfigurationError(f"{setting_name} must be a positive integer")
    return value


def _optional_path(value: Any, project_root: Path) -> Path | None:
    """Resolve a configured optional path without inventing machine-specific defaults."""
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise ConfigurationError("Optional path configuration values must be strings")
    candidate = Path(value)
    return candidate if candidate.is_absolute() else (project_root / candidate).resolve()


def _boolean(value: Any, setting_name: str) -> bool:
    """Validate a boolean setting."""
    if not isinstance(value, bool):
        raise ConfigurationError(f"{setting_name} must be a boolean")
    return value


def _ensure_runtime_folders(settings: ApplicationSettings) -> None:
    """Create configured runtime folders when they do not already exist."""
    for folder in (
        settings.warehouse_folder,
        settings.output_folder,
        settings.log_folder,
        settings.powerbi_folder,
        settings.business_profile_folder,
        settings.metadata_folder,
    ):
        folder.mkdir(parents=True, exist_ok=True)
