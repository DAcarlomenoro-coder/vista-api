"""Metadata domain adapter: constructs/reuses the exact Desktop objects and
translates between them and this API's DTOs. Every size/collision/duplicate
check is performed by the imported Desktop code -- nothing here re-checks a
value the Desktop methods already check.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from vista_api.desktop_bootstrap import ensure_desktop_domain_importable

ensure_desktop_domain_importable()  # must run before the Desktop imports below

from app.config_loader import ApplicationSettings, load_application_settings  # noqa: E402
from ingestion.reference_data_repository import LocalFileReferenceDataRepository, NullReferenceDataRepository, ReferenceDataRepository  # noqa: E402
from metadata.metadata_loader import MetadataError, MetadataLoader  # noqa: E402
from metadata.metadata_model import ColumnMetadata, ColumnRole, MetadataSchema  # noqa: E402
from metadata.schema_draft import ColumnDraft, SchemaDraft, SchemaDraftError  # noqa: E402
from metadata.schema_exporter import to_json as schema_to_json  # noqa: E402
from models.session_state import SessionState  # noqa: E402
from profiles.profile_loader import ProfileLoader  # noqa: E402
from services.processing_service import (  # noqa: E402
    _MAX_IMPORTED_TEMPLATE_BYTES,
    MetadataTemplateNameCollisionError,
    MetadataTemplateTooLargeError,
    MetadataTemplateTooManyColumnsError,
    ProcessingService,
)

from vista_api.config import get_settings
from vista_api.dto.metadata import ColumnDraftDTO, ColumnDraftRequest, ColumnMetadataDTO, MetadataSchemaDTO, SchemaDraftDTO
from vista_api.session_manager import SessionRecord

MAX_IMPORT_BYTES = _MAX_IMPORTED_TEMPLATE_BYTES  # re-exported, not re-defined, so the limit never drifts from Desktop's

_shared_metadata_loader: MetadataLoader | None = None
_shared_profile_loader: ProfileLoader | None = None
_shared_desktop_settings: ApplicationSettings | None = None
_shared_reference_data_repository: ReferenceDataRepository | None = None


def get_shared_governance_policy() -> dict[str, object]:
    """The real governance policy from Desktop's own config/app_settings.json
    (thresholds/penalties/score_version) -- WEB-008's run_validation() calls
    governance.scoring.calculate_score()/GovernanceEngine.evaluate(), both of
    which index this dict directly (settings["key"], no .get() default), so
    an empty policy is not a harmless placeholder here: it raises KeyError
    the moment validation runs. Loaded once (this is the one place vista-api
    reads that config file) and shared read-only across every session."""
    global _shared_desktop_settings
    if _shared_desktop_settings is None:
        _shared_desktop_settings = load_application_settings(get_settings().vista_desktop_path)
    return dict(_shared_desktop_settings.governance)


def get_shared_reference_data_repository() -> ReferenceDataRepository:
    """WEB-008: referential-integrity rules (e.g. the ESIP Sales profile's)
    resolve logical dataset names -- e.g. 'DimDate' -- via whatever
    ReferenceDataRepository ProcessingService was given; the default is
    NullReferenceDataRepository, which raises the moment such a rule is
    actually evaluated. Desktop's own config/app_settings.json already
    points reference_data_folder at the real CSV pack
    (data/reference/esip_sales/); reused verbatim, never re-pointed here."""
    global _shared_reference_data_repository
    if _shared_reference_data_repository is None:
        get_shared_governance_policy()  # ensures _shared_desktop_settings is loaded
        folder = _shared_desktop_settings.reference_data_folder
        _shared_reference_data_repository = LocalFileReferenceDataRepository(folder) if folder else NullReferenceDataRepository()
    return _shared_reference_data_repository


def get_shared_metadata_loader() -> MetadataLoader:
    """The built-in MetadataLoader is stateless and read-only -- one shared
    instance for every session, per the approved SESSION MODEL."""
    global _shared_metadata_loader
    if _shared_metadata_loader is None:
        _shared_metadata_loader = MetadataLoader(get_settings().vista_desktop_path / "metadata")
    return _shared_metadata_loader


def get_shared_profile_loader() -> ProfileLoader:
    """The built-in ProfileLoader is stateless and read-only -- one shared
    instance for every session (WEB-004: the profiles router needs the same
    ProcessingService instance this module constructs to actually see
    built-in profiles, which requires passing profile_loader here)."""
    global _shared_profile_loader
    if _shared_profile_loader is None:
        _shared_profile_loader = ProfileLoader(get_settings().vista_desktop_path / "profiles")
    return _shared_profile_loader


def get_metadata_service(session: SessionRecord) -> ProcessingService:
    """Lazily construct and cache the one ProcessingService this session
    owns (holding this session's own, isolated MetadataSchemaRegistry AND
    ProfileRegistry -- the same instance is reused by the profiles router's
    adapter, since Desktop ties both registries to one ProcessingService).

    governance_policy is Desktop's own real policy (see
    get_shared_governance_policy): WEB-008's validation/jobs endpoints share
    this same instance and call run_validation(), which requires it.
    """
    if session.metadata_service is None:
        session.metadata_service = ProcessingService(
            session=SessionState(), governance_policy=get_shared_governance_policy(),
            metadata_loader=get_shared_metadata_loader(), profile_loader=get_shared_profile_loader(),
            reference_data_repository=get_shared_reference_data_repository(),
        )
    return session.metadata_service


def list_available_schema_names(service: ProcessingService) -> list[str]:
    """Built-in + session-registered names, deduplicated.

    Mirrors the same set-union ProcessingService.list_available_profiles()
    already does for profiles; MetadataSchema has no equivalent convenience
    method to call instead, so this composition lives here rather than
    inside Desktop code (which this package must not modify).
    """
    try:
        built_in = set(get_shared_metadata_loader().list())
    except MetadataError:
        built_in = set()
    session_names = set(service._imported_schema_registry.list())
    return sorted(built_in | session_names)


def resolve_schema(service: ProcessingService, name: str) -> MetadataSchema:
    """Session schema first, then built-in.

    Mirrors ProcessingService.get_profile()'s own fallback order for
    profiles; no equivalent exists on ProcessingService for metadata yet,
    so the same ordering is replicated here rather than inside Desktop code.
    """
    try:
        return service._imported_schema_registry.get(name)
    except MetadataError:
        pass
    return service.get_metadata_schema(name)


def column_metadata_to_dto(column: ColumnMetadata) -> ColumnMetadataDTO:
    return ColumnMetadataDTO(
        name=column.name, data_type=column.data_type, required=column.required, nullable=column.nullable,
        role=column.role.value, business_category=column.business_category,
        aliases=list(column.aliases), description=column.description,
    )


def schema_to_dto(schema: MetadataSchema) -> MetadataSchemaDTO:
    return MetadataSchemaDTO(
        name=schema.name, version=schema.version, description=schema.description,
        key_columns=list(schema.key_columns), expected_headers=list(schema.expected_headers),
        columns=[column_metadata_to_dto(column) for column in schema.columns],
    )


def column_draft_to_dto(column: ColumnDraft) -> ColumnDraftDTO:
    return ColumnDraftDTO(
        name=column.name, data_type=column.data_type, required=column.required, nullable=column.nullable,
        role=column.role.value, business_category=column.business_category,
        aliases=list(column.aliases), description=column.description,
    )


def draft_to_dto(draft_id: str, draft: SchemaDraft) -> SchemaDraftDTO:
    return SchemaDraftDTO(
        draft_id=draft_id, name=draft.name, version=draft.version, description=draft.description,
        key_columns=list(draft.key_columns), expected_headers=list(draft.expected_headers),
        columns=[column_draft_to_dto(column) for column in draft.columns], is_dirty=draft.is_dirty,
    )


def column_request_to_draft(request: ColumnDraftRequest) -> ColumnDraft:
    """role is validated by constructing the real ColumnRole enum -- an
    invalid value raises the same ValueError Desktop's own MetadataLoader
    relies on (ColumnRole(raw_value)), never a hand-written allow-list."""
    return ColumnDraft(
        name=request.name, data_type=request.data_type, required=request.required, nullable=request.nullable,
        role=ColumnRole(request.role), business_category=request.business_category,
        aliases=tuple(request.aliases), description=request.description,
    )


def write_temp_json(content: bytes) -> Path:
    """Write uploaded bytes to a request-scoped temp file so the existing
    MetadataLoader.load_definition()/ProcessingService.import_metadata_template()
    can read it exactly as Desktop does from a real file path. The caller is
    responsible for deleting it once done (see the /metadata/import router)."""
    handle = tempfile.NamedTemporaryFile(delete=False, suffix=".json")
    try:
        handle.write(content)
    finally:
        handle.close()
    return Path(handle.name)


__all__ = [
    "MAX_IMPORT_BYTES",
    "MetadataError",
    "MetadataTemplateNameCollisionError",
    "MetadataTemplateTooLargeError",
    "MetadataTemplateTooManyColumnsError",
    "SchemaDraft",
    "SchemaDraftError",
    "column_request_to_draft",
    "draft_to_dto",
    "get_metadata_service",
    "get_shared_governance_policy",
    "get_shared_metadata_loader",
    "get_shared_reference_data_repository",
    "list_available_schema_names",
    "resolve_schema",
    "schema_to_dto",
    "schema_to_json",
    "write_temp_json",
]
