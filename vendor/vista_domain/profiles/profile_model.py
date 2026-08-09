"""Extensible, declarative business profile model."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BusinessProfile:
    """A profile ready to carry validation and downstream mapping definitions."""

    name: str
    required_columns: tuple[str, ...] = ()
    expected_data_types: dict[str, str] | None = None
    business_rules: tuple[dict[str, object], ...] = ()
    etl_mappings: dict[str, object] | None = None
    warehouse_mappings: dict[str, object] | None = None
    powerbi_model_configuration: dict[str, object] | None = None
    expected_headers: tuple[str, ...] = ()
    duplicate_columns: tuple[str, ...] = ()
    missing_value_columns: tuple[str, ...] = ()
    cross_column_rules: tuple[dict[str, object], ...] = ()
    referential_integrity_rules: tuple[dict[str, object], ...] = ()
    metadata_schema_name: str | None = None
