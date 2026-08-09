"""Mutable, session-scoped draft builder for MetadataSchema.

MetadataSchema and ColumnMetadata remain immutable; SchemaDraft/ColumnDraft
are the only mutable containers, and build() is the sole path back to the
real, unchanged models. Never persisted -- purely an in-memory editing aid.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from metadata.metadata_loader import MetadataError
from metadata.metadata_model import ColumnMetadata, ColumnRole, MetadataSchema


def parse_aliases(raw: str) -> tuple[str, ...]:
    """Split a comma-separated string into a normalized tuple: trimmed, no empties."""
    return tuple(alias.strip() for alias in raw.split(",") if alias.strip())


class SchemaDraftError(MetadataError):
    """Raised for invalid SchemaDraft operations (e.g. duplicate column names)."""


@dataclass
class ColumnDraft:
    """Mutable, form-shaped mirror of ColumnMetadata."""

    name: str
    data_type: str
    required: bool = True
    nullable: bool = True
    role: ColumnRole = ColumnRole.UNCLASSIFIED
    business_category: str | None = None
    aliases: tuple[str, ...] = field(default_factory=tuple)
    description: str | None = None

    def to_column_metadata(self) -> ColumnMetadata:
        return ColumnMetadata(
            name=self.name, data_type=self.data_type, required=self.required, nullable=self.nullable,
            role=self.role, business_category=self.business_category, aliases=self.aliases, description=self.description,
        )

    @classmethod
    def from_column_metadata(cls, column: ColumnMetadata) -> "ColumnDraft":
        return cls(
            name=column.name, data_type=column.data_type, required=column.required, nullable=column.nullable,
            role=column.role, business_category=column.business_category, aliases=column.aliases, description=column.description,
        )


class SchemaDraft:
    """Mutable builder for one MetadataSchema; tracks whether it has unsaved changes."""

    def __init__(self, name: str = "", version: str = "1.0", description: str | None = None) -> None:
        self.name = name
        self.version = version
        self.description = description
        self.key_columns: list[str] = []
        self.expected_headers: list[str] = []
        self.columns: list[ColumnDraft] = []
        self._dirty = False

    @property
    def is_dirty(self) -> bool:
        return self._dirty

    def mark_clean(self) -> None:
        self._dirty = False

    def _mark_dirty(self) -> None:
        self._dirty = True

    @classmethod
    def from_schema(cls, schema: MetadataSchema) -> "SchemaDraft":
        """Create a detached mutable copy -- never touches the source schema."""
        draft = cls(name=schema.name, version=schema.version, description=schema.description)
        draft.key_columns = list(schema.key_columns)
        draft.expected_headers = list(schema.expected_headers)
        draft.columns = [ColumnDraft.from_column_metadata(column) for column in schema.columns]
        draft.mark_clean()
        return draft

    def set_name(self, name: str) -> None:
        self.name = name
        self._mark_dirty()

    def set_version(self, version: str) -> None:
        self.version = version
        self._mark_dirty()

    def set_description(self, description: str | None) -> None:
        self.description = description
        self._mark_dirty()

    def set_key_columns(self, key_columns: list[str] | tuple[str, ...]) -> None:
        self.key_columns = list(key_columns)
        self._mark_dirty()

    def set_expected_headers(self, expected_headers: list[str] | tuple[str, ...]) -> None:
        self.expected_headers = list(expected_headers)
        self._mark_dirty()

    def add_column(self, column: ColumnDraft) -> None:
        if any(existing.name == column.name for existing in self.columns):
            raise SchemaDraftError(f"A column named '{column.name}' already exists.")
        self.columns.append(column)
        self._mark_dirty()

    def update_column(self, existing_name: str, column: ColumnDraft) -> None:
        """Replace the column named existing_name in place, preserving order.

        column.name may equal existing_name (no rename) or a new, unused name.
        Renaming updates any key_columns/expected_headers references so the
        draft stays internally consistent.
        """
        index = next((i for i, c in enumerate(self.columns) if c.name == existing_name), None)
        if index is None:
            raise SchemaDraftError(f"No column named '{existing_name}' exists.")
        if column.name != existing_name and any(c.name == column.name for c in self.columns):
            raise SchemaDraftError(f"A column named '{column.name}' already exists.")

        self.columns[index] = column
        if column.name != existing_name:
            self.key_columns = [column.name if name == existing_name else name for name in self.key_columns]
            self.expected_headers = [column.name if name == existing_name else name for name in self.expected_headers]
        self._mark_dirty()

    def remove_column(self, name: str) -> None:
        """Remove the named column and drop any stale key_columns/expected_headers references."""
        index = next((i for i, c in enumerate(self.columns) if c.name == name), None)
        if index is None:
            raise SchemaDraftError(f"No column named '{name}' exists.")
        del self.columns[index]
        self.key_columns = [existing for existing in self.key_columns if existing != name]
        self.expected_headers = [existing for existing in self.expected_headers if existing != name]
        self._mark_dirty()

    def build(self) -> MetadataSchema:
        """Compile the current draft into a real, immutable MetadataSchema."""
        return MetadataSchema(
            name=self.name,
            version=self.version,
            description=self.description,
            key_columns=tuple(self.key_columns),
            expected_headers=tuple(self.expected_headers),
            columns=tuple(column.to_column_metadata() for column in self.columns),
        )
