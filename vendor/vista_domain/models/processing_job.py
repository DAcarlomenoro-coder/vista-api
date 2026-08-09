"""Immutable input contract for an ESIP validation run."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

import pandas as pd

from models.dataset_metadata import DatasetMetadata
from profiles.profile_model import BusinessProfile


@dataclass(frozen=True, slots=True)
class ProcessingJob:
    """A read-only snapshot of the selected dataset and its business profile."""

    metadata: DatasetMetadata
    dataset: pd.DataFrame
    profile: BusinessProfile
    job_id: str = ""
    created_at: datetime | None = None
    validation_status: str = "Not run"

    def __post_init__(self) -> None:
        """Assign a collision-resistant identity without changing source data."""
        if not self.job_id:
            object.__setattr__(self, "job_id", str(uuid4()))
        if self.created_at is None:
            object.__setattr__(self, "created_at", datetime.now(timezone.utc))
