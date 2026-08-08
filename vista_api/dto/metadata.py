"""Metadata DTOs -- each mirrors an existing Desktop dataclass field-for-field
(metadata.metadata_model.ColumnMetadata/MetadataSchema,
metadata.schema_draft.ColumnDraft/SchemaDraft). No field is renamed, added,
or dropped relative to its Desktop counterpart; role is the one exception in
representation only (Desktop's ColumnRole enum -> a plain string here), not
in semantics.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ColumnMetadataDTO(BaseModel):
    """Mirrors metadata.metadata_model.ColumnMetadata."""

    name: str
    data_type: str
    required: bool = True
    nullable: bool = True
    role: str = "unclassified"
    business_category: str | None = None
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None


class MetadataSchemaDTO(BaseModel):
    """Mirrors metadata.metadata_model.MetadataSchema."""

    name: str
    version: str = "1.0"
    columns: list[ColumnMetadataDTO] = Field(default_factory=list)
    key_columns: list[str] = Field(default_factory=list)
    expected_headers: list[str] = Field(default_factory=list)
    description: str | None = None


class ColumnDraftDTO(BaseModel):
    """Mirrors metadata.schema_draft.ColumnDraft."""

    name: str
    data_type: str
    required: bool = True
    nullable: bool = True
    role: str = "unclassified"
    business_category: str | None = None
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None


class SchemaDraftDTO(BaseModel):
    """Mirrors metadata.schema_draft.SchemaDraft, plus the server-assigned
    draft_id this API layer introduces so a caller can address a specific
    in-progress draft across requests."""

    draft_id: str
    name: str
    version: str
    description: str | None = None
    key_columns: list[str] = Field(default_factory=list)
    expected_headers: list[str] = Field(default_factory=list)
    columns: list[ColumnDraftDTO] = Field(default_factory=list)
    is_dirty: bool = False


class SchemaListResponse(BaseModel):
    schemas: list[str]


class SchemaDraftPatchRequest(BaseModel):
    """Only schema-level fields; column edits go through the dedicated
    column endpoints, matching SchemaDraft's own method boundaries."""

    name: str | None = None
    version: str | None = None
    description: str | None = None
    key_columns: list[str] | None = None
    expected_headers: list[str] | None = None


class ColumnDraftRequest(BaseModel):
    """Request body for adding or replacing one column."""

    name: str
    data_type: str
    required: bool = True
    nullable: bool = True
    role: str = "unclassified"
    business_category: str | None = None
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None
