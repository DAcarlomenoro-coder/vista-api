"""Auditable deterministic data-quality score."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime

@dataclass(frozen=True, slots=True)
class DataQualityScore:
    score: float; quality_band: str; total_checks: int; passed_checks: int; warning_checks: int; error_checks: int; critical_error_count: int; calculated_at: datetime; explanation: tuple[str, ...]; score_version: str
