"""Load declarative dataset metadata schemas from JSON definitions."""

from __future__ import annotations

import json
from pathlib import Path

from metadata.metadata_model import ColumnMetadata, ColumnRole, MetadataSchema

_DATA_TYPES = ("string", "number", "datetime", "boolean")
_REQUIRED_COLUMN_KEYS = ("name", "data_type")


class MetadataError(ValueError):
    """Raised when metadata schema definitions are unavailable or malformed."""


def _validate_columns(schema_name: str, columns: tuple[object, ...]) -> None:
    seen_names: set[str] = set()
    for index, column in enumerate(columns):
        label = f"schema '{schema_name}', columns[{index}]"
        if not isinstance(column, dict):
            raise MetadataError(f"{label} must be an object.")

        missing = [key for key in _REQUIRED_COLUMN_KEYS if key not in column]
        if missing:
            raise MetadataError(f"{label} is missing required keys: {', '.join(missing)}.")

        name = column["name"]
        if not isinstance(name, str) or not name.strip():
            raise MetadataError(f"{label} has an invalid 'name'; it must be a non-empty string.")
        if name in seen_names:
            raise MetadataError(f"schema '{schema_name}' has a duplicate column name: '{name}'.")
        seen_names.add(name)

        if column["data_type"] not in _DATA_TYPES:
            raise MetadataError(f"{label} ('{name}') has an unsupported 'data_type': {column['data_type']!r}.")

        if "required" in column and not isinstance(column["required"], bool):
            raise MetadataError(f"{label} ('{name}') has an invalid 'required'; it must be a boolean.")
        if "nullable" in column and not isinstance(column["nullable"], bool):
            raise MetadataError(f"{label} ('{name}') has an invalid 'nullable'; it must be a boolean.")

        if "role" in column:
            try:
                ColumnRole(column["role"])
            except ValueError as error:
                raise MetadataError(f"{label} ('{name}') has an unsupported 'role': {column['role']!r}.") from error

        if "business_category" in column and column["business_category"] is not None and not isinstance(column["business_category"], str):
            raise MetadataError(f"{label} ('{name}') has an invalid 'business_category'; it must be a string.")

        if "aliases" in column and (
            not isinstance(column["aliases"], (list, tuple)) or not all(isinstance(alias, str) for alias in column["aliases"])
        ):
            raise MetadataError(f"{label} ('{name}') has an invalid 'aliases'; it must be a list of strings.")


class MetadataLoader:
    """Discover and load metadata schema definitions."""

    def __init__(self, metadata_folder: Path) -> None:
        self._definitions_folder = metadata_folder / "definitions"

    def list(self) -> tuple[str, ...]:
        """Return names from available JSON definitions, sorted for stable listing."""
        schemas = tuple(self.load_definition(path).name for path in sorted(self._definitions_folder.glob("*.json")))
        if not schemas:
            raise MetadataError("No metadata schema definitions were found.")
        return schemas

    def load(self, name: str) -> MetadataSchema:
        """Return a named metadata schema or raise a safe domain error."""
        for path in self._definitions_folder.glob("*.json"):
            schema = self.load_definition(path)
            if schema.name == name:
                return schema
        raise MetadataError(f"Metadata schema '{name}' was not found.")

    @staticmethod
    def load_definition(path: Path) -> MetadataSchema:
        """Convert a single JSON definition to an extensible typed model."""
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            name = str(raw["name"])
            raw_columns = tuple(raw.get("columns", []))
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as error:
            raise MetadataError(f"Invalid metadata schema definition: {path.name}") from error

        _validate_columns(name, raw_columns)

        try:
            columns = tuple(
                ColumnMetadata(
                    name=str(column["name"]),
                    data_type=str(column["data_type"]),
                    required=bool(column.get("required", True)),
                    nullable=bool(column.get("nullable", True)),
                    role=ColumnRole(column["role"]) if "role" in column else ColumnRole.UNCLASSIFIED,
                    business_category=column.get("business_category"),
                    aliases=tuple(str(alias) for alias in column.get("aliases", [])),
                    description=column.get("description"),
                )
                for column in raw_columns
            )
            return MetadataSchema(
                name=name,
                version=str(raw.get("version", "1.0")),
                columns=columns,
                key_columns=tuple(str(value) for value in raw.get("key_columns", [])),
                expected_headers=tuple(str(value) for value in raw.get("expected_headers", [])),
                description=raw.get("description"),
            )
        except (KeyError, TypeError) as error:
            raise MetadataError(f"Invalid metadata schema definition: {path.name}") from error
