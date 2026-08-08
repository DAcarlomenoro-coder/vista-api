"""Job domain adapter: reuses the exact Desktop job-creation path
(ProcessingService.create_job(), which itself calls SessionState.create_job +
update_history) and the exact active-job read/clear operations Desktop's own
SessionState already exposes. No job or size/collision logic is
reimplemented here.
"""

from __future__ import annotations

from vista_api.desktop_bootstrap import ensure_desktop_domain_importable

ensure_desktop_domain_importable()  # must run before the Desktop imports below

from profiles.profile_loader import ProfileError  # noqa: E402
from services.processing_service import ProcessingService  # noqa: E402

from vista_api.adapters.metadata import get_metadata_service
from vista_api.dto.jobs import ActiveJobResponse
from vista_api.session_manager import SessionRecord


def get_processing_service(session: SessionRecord) -> ProcessingService:
    """The same shared ProcessingService instance metadata/profiles already
    use for this session -- Desktop ties one SessionState (and therefore one
    active job) to one ProcessingService, so jobs must share it too."""
    return get_metadata_service(session)


def active_job_response(service: ProcessingService) -> ActiveJobResponse:
    """SessionState.get_active_workspace() is the exact snapshot Desktop's
    own GUI reads to render the current job -- reused verbatim. Reaching
    into ProcessingService's _session is necessary because ProcessingService
    itself exposes no public getter for the active job (only create_job(),
    a write); this mirrors the identical, already-approved exception in
    adapters/metadata.py's resolve_schema()/list_available_schema_names()."""
    snapshot = service._session.get_active_workspace()  # noqa: SLF001
    return ActiveJobResponse(
        active=snapshot.job_id is not None,
        job_id=snapshot.job_id, filename=snapshot.filename, profile_name=snapshot.profile_name,
        row_count=snapshot.row_count, column_count=snapshot.column_count,
        column_names=list(snapshot.column_names), extension=snapshot.extension,
        file_size_bytes=snapshot.file_size_bytes, encoding=snapshot.encoding,
        worksheet_name=snapshot.worksheet_name, validation_status=snapshot.validation_status,
        warning_count=snapshot.warning_count, error_count=snapshot.error_count,
        stale=snapshot.stale, updated_at=snapshot.updated_at,
    )


def clear_active_job(service: ProcessingService) -> None:
    """SessionState.clear_active_job() is an existing, safe, in-memory-only
    Desktop operation (no disk write, no validation-state side effect beyond
    what clearing the job itself implies) -- reused verbatim; see
    active_job_response()'s docstring for why `_session` is reached here."""
    service._session.clear_active_job()  # noqa: SLF001


__all__ = ["ProfileError", "active_job_response", "clear_active_job", "get_processing_service"]
