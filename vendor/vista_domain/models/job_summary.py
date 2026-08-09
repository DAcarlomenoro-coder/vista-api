"""Lightweight session-history record; never retains a DataFrame."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
@dataclass(frozen=True, slots=True)
class JobSummary:
 job_id:str; filename:str; profile:str; created_at:datetime; row_count:int; column_count:int; validation_status:str; quality_score:float|None; quality_band:str|None; automated_decision:str|None; effective_decision:str|None; etl_ready:bool; stale:bool
