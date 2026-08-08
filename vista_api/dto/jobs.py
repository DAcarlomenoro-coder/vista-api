"""Job DTOs. ActiveJobResponse mirrors models.session_state.ActiveWorkspaceSnapshot
field-for-field, minus source_path (never exposed) -- and doubles as the
"typed job summary" returned by job creation, since both describe the exact
same session-scoped active-job concept; a second, near-duplicate DTO would
just restate the same fields.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CreateJobRequest(BaseModel):
    dataset_id: str
    profile_name: str


class ActiveJobResponse(BaseModel):
    active: bool
    job_id: str | None = None
    filename: str | None = None
    profile_name: str | None = None
    row_count: int | None = None
    column_count: int | None = None
    column_names: list[str] = Field(default_factory=list)
    extension: str | None = None
    file_size_bytes: int | None = None
    encoding: str | None = None
    worksheet_name: str | None = None
    validation_status: str = "Not run"
    warning_count: int = 0
    error_count: int = 0
    stale: bool = False
    updated_at: datetime | None = None
