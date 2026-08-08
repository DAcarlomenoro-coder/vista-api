"""Profile domain adapter: constructs/reuses the exact Desktop objects and
translates between them and this API's DTOs. Every size/collision/duplicate
check happens inside the imported Desktop functions/methods -- nothing here
re-checks a value they already check, and nothing here reaches into a
private ProcessingService attribute (see WEB-004 scope: only the public
ProcessingService methods listed in REUSE ONLY are called).
"""

from __future__ import annotations

from vista_api.desktop_bootstrap import ensure_desktop_domain_importable

ensure_desktop_domain_importable()  # must run before the Desktop imports below

from metadata.metadata_model import MetadataSchema  # noqa: E402
from profiles.profile_draft import ProfileDraft, ProfileDraftError  # noqa: E402
from profiles.profile_exporter import to_json as profile_to_json  # noqa: E402
from profiles.profile_loader import ProfileError  # noqa: E402
from profiles.profile_model import BusinessProfile  # noqa: E402
from services.processing_service import (  # noqa: E402
    _MAX_IMPORTED_PROFILE_BYTES,
    ProcessingService,
    ProfileExportError,
    ProfileImportInvalidError,
    ProfileImportNameCollisionError,
    ProfileImportTooLargeError,
    UnsupportedProfileExportDestinationError,
)

from vista_api.adapters.metadata import get_metadata_service, write_temp_json
from vista_api.dto.profiles import BusinessProfileDTO, ProfileDraftDTO, ProfileDraftPatchRequest
from vista_api.session_manager import SessionRecord

MAX_IMPORT_BYTES = _MAX_IMPORTED_PROFILE_BYTES  # re-exported, not re-defined, so the limit never drifts from Desktop's


def get_profile_service(session: SessionRecord) -> ProcessingService:
    """The same ProcessingService instance the metadata router's adapter
    constructs/caches for this session -- one instance per session, shared
    across domains, since Desktop ties both the MetadataSchemaRegistry and
    the ProfileRegistry to a single ProcessingService."""
    return get_metadata_service(session)


def profile_to_dto(profile: BusinessProfile) -> BusinessProfileDTO:
    return BusinessProfileDTO(
        name=profile.name,
        required_columns=list(profile.required_columns),
        expected_data_types=dict(profile.expected_data_types or {}),
        business_rules=list(profile.business_rules),
        etl_mappings=profile.etl_mappings,
        warehouse_mappings=profile.warehouse_mappings,
        powerbi_model_configuration=profile.powerbi_model_configuration,
        expected_headers=list(profile.expected_headers),
        duplicate_columns=list(profile.duplicate_columns),
        missing_value_columns=list(profile.missing_value_columns),
        cross_column_rules=list(profile.cross_column_rules),
        referential_integrity_rules=list(profile.referential_integrity_rules),
        metadata_schema_name=profile.metadata_schema_name,
    )


def draft_to_dto(draft_id: str, draft: ProfileDraft) -> ProfileDraftDTO:
    return ProfileDraftDTO(
        draft_id=draft_id,
        name=draft.name,
        generated_from_schema=draft.generated_from_schema,
        required_columns=list(draft.required_columns),
        expected_headers=list(draft.expected_headers),
        duplicate_columns=list(draft.duplicate_columns),
        missing_value_columns=list(draft.missing_value_columns),
        expected_data_types=dict(draft.expected_data_types),
        business_rules=list(draft.business_rules),
        cross_column_rules=list(draft.cross_column_rules),
        referential_integrity_rules=list(draft.referential_integrity_rules),
        etl_mappings=draft.etl_mappings,
        warehouse_mappings=draft.warehouse_mappings,
        powerbi_model_configuration=draft.powerbi_model_configuration,
        is_dirty=draft.is_dirty,
    )


def build_draft_from_metadata_schema(schema: MetadataSchema, service: ProcessingService) -> ProfileDraft:
    """Generate + register a profile from a MetadataSchema (reusing
    ProcessingService.generate_and_register_profile() exactly as Desktop's
    Metadata Designer does), then wrap the registered profile in a
    detached, clean ProfileDraft -- mirroring Desktop's own
    "Generate Validation Profile" hand-off into Profile Designer. Metadata
    provenance (generated_from_schema/metadata_schema_name) and all five
    generated structural mappings are preserved because both
    generate_and_register_profile() and ProfileDraft.from_profile() already
    guarantee that; nothing here invents a business rule."""
    profile = service.generate_and_register_profile(schema)
    return ProfileDraft.from_profile(profile)


def apply_patch(draft: ProfileDraft, request: ProfileDraftPatchRequest) -> None:
    """Apply only the structural edits VISTA Desktop's Profile Designer
    already supports. List fields are diffed against the draft's current
    values and applied through ProfileDraft's own mutators, so every
    duplicate/missing-column check still happens inside Desktop code."""
    if request.name is not None:
        draft.name = request.name
        draft._mark_dirty()
    if request.required_columns is not None:
        _sync_list(draft.required_columns, request.required_columns, draft.add_required_column, draft.remove_required_column)
    if request.duplicate_columns is not None:
        _sync_list(draft.duplicate_columns, request.duplicate_columns, draft.add_duplicate_column, draft.remove_duplicate_column)
    if request.missing_value_columns is not None:
        _sync_list(
            draft.missing_value_columns, request.missing_value_columns,
            draft.add_missing_value_column, draft.remove_missing_value_column,
        )
    if request.expected_headers is not None:
        _sync_toggle(draft.expected_headers, request.expected_headers, draft.toggle_expected_header)
    if request.expected_data_types is not None:
        for column, data_type in request.expected_data_types.items():
            if draft.expected_data_types.get(column) != data_type:
                draft.set_data_type(column, data_type)


def _sync_list(current: list[str], desired: list[str], add, remove) -> None:
    current_set, desired_set = set(current), set(desired)
    for name in current_set - desired_set:
        remove(name)
    for name in desired_set - current_set:
        add(name)


def _sync_toggle(current: list[str], desired: list[str], toggle) -> None:
    for name in set(current) ^ set(desired):
        toggle(name)


__all__ = [
    "MAX_IMPORT_BYTES",
    "ProfileDraft",
    "ProfileDraftError",
    "ProfileError",
    "ProfileExportError",
    "ProfileImportInvalidError",
    "ProfileImportNameCollisionError",
    "ProfileImportTooLargeError",
    "UnsupportedProfileExportDestinationError",
    "apply_patch",
    "build_draft_from_metadata_schema",
    "draft_to_dto",
    "get_profile_service",
    "profile_to_dto",
    "profile_to_json",
    "write_temp_json",
]
