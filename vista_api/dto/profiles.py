"""Profile DTOs -- each mirrors an existing Desktop dataclass field-for-field
(profiles.profile_model.BusinessProfile, profiles.profile_draft.ProfileDraft).
No field is renamed, added, or dropped relative to its Desktop counterpart.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class BusinessProfileDTO(BaseModel):
    """Mirrors profiles.profile_model.BusinessProfile."""

    name: str
    required_columns: list[str] = Field(default_factory=list)
    expected_data_types: dict[str, str] = Field(default_factory=dict)
    business_rules: list[dict] = Field(default_factory=list)
    etl_mappings: dict | None = None
    warehouse_mappings: dict | None = None
    powerbi_model_configuration: dict | None = None
    expected_headers: list[str] = Field(default_factory=list)
    duplicate_columns: list[str] = Field(default_factory=list)
    missing_value_columns: list[str] = Field(default_factory=list)
    cross_column_rules: list[dict] = Field(default_factory=list)
    referential_integrity_rules: list[dict] = Field(default_factory=list)
    metadata_schema_name: str | None = None


class ProfileDraftDTO(BaseModel):
    """Mirrors profiles.profile_draft.ProfileDraft, plus the server-assigned
    draft_id this API layer introduces so a caller can address a specific
    in-progress draft across requests."""

    draft_id: str
    name: str
    generated_from_schema: str | None = None
    required_columns: list[str] = Field(default_factory=list)
    expected_headers: list[str] = Field(default_factory=list)
    duplicate_columns: list[str] = Field(default_factory=list)
    missing_value_columns: list[str] = Field(default_factory=list)
    expected_data_types: dict[str, str] = Field(default_factory=dict)
    business_rules: list[dict] = Field(default_factory=list)
    cross_column_rules: list[dict] = Field(default_factory=list)
    referential_integrity_rules: list[dict] = Field(default_factory=list)
    etl_mappings: dict | None = None
    warehouse_mappings: dict | None = None
    powerbi_model_configuration: dict | None = None
    is_dirty: bool = False


class ProfileListResponse(BaseModel):
    profiles: list[str]


class ProfileDraftPatchRequest(BaseModel):
    """Only the structural fields VISTA Desktop's Profile Designer already
    supports. List fields are full replacements: the adapter diffs them
    against the draft's current lists and applies the delta through
    ProfileDraft's own add/remove/toggle mutators, so every duplicate/
    missing-column check still runs inside Desktop code, never here."""

    name: str | None = None
    required_columns: list[str] | None = None
    expected_headers: list[str] | None = None
    duplicate_columns: list[str] | None = None
    missing_value_columns: list[str] | None = None
    expected_data_types: dict[str, str] | None = None
