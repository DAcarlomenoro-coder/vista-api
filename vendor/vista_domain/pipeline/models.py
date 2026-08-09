from __future__ import annotations
from dataclasses import dataclass,field
from datetime import datetime,timezone
from enum import StrEnum
from uuid import uuid4
from models.processing_job import ProcessingJob
from models.session_state import SessionState
class PipelineStatus(StrEnum): NOT_STARTED="Not started"; BLOCKED="Blocked"; RUNNING="Running"; COMPLETED="Completed"; COMPLETED_WITH_WARNINGS="Completed with warnings"; FAILED="Failed"
class StageStatus(StrEnum): COMPLETED="Completed"; BLOCKED="Blocked"; SKIPPED="Skipped"; FAILED="Failed"
@dataclass(frozen=True,slots=True)
class PipelineReadiness: ready:bool; blocking_reasons:tuple[str,...]; warning_reasons:tuple[str,...]; job_id:str|None; validation_reference:str|None; effective_decision:str|None; evaluated_at:datetime
@dataclass(frozen=True,slots=True)
class StageResult: stage_id:str; stage_name:str; status:StageStatus; message:str; started_at:datetime; completed_at:datetime; warnings:tuple[str,...]=()
@dataclass(frozen=True,slots=True)
class PipelineRun: run_id:str; job_id:str; status:PipelineStatus; started_at:datetime; completed_at:datetime; stages:tuple[StageResult,...]; warning_count:int; error_count:int; pipeline_version:str="0.7.0-alpha"
@dataclass(frozen=True,slots=True)
class PipelineContext: session:SessionState; run_id:str=field(default_factory=lambda:str(uuid4())); job:ProcessingJob|None=None
