"""Report DTO -- thin wrapper only. Reuses ValidationOutcomeDTO (WEB-008)
verbatim for the validation/governance/pipeline summary rather than
duplicating that structure; adds only the two fields the Reports page needs
that ValidationOutcomeDTO doesn't carry: whether a report is available at
all, and which export formats exist.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from vista_api.dto.validation import ValidationOutcomeDTO


class ReportAvailabilityDTO(BaseModel):
    has_validation: bool
    outcome: ValidationOutcomeDTO | None = None
    available_formats: list[str] = Field(default_factory=list)
