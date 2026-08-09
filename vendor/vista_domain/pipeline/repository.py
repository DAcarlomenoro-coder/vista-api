"""Immutable summaries and revision-aware in-memory pipeline run repository."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from pipeline.models import PipelineRun,StageResult

class PipelineRepositoryError(Exception): pass
class DuplicatePipelineRunError(PipelineRepositoryError): pass
class PipelineRunNotFoundError(PipelineRepositoryError): pass
class InvalidRetentionLimitError(PipelineRepositoryError): pass
class InvalidPipelineRunError(PipelineRepositoryError): pass
@dataclass(frozen=True,slots=True)
class StageResultSummary:
 stage_id:str;stage_name:str;status:str;duration_seconds:float;warning_count:int;error_count:int;message:str;required_stage:bool;stage_version:str;records_processed:int|None;failure_code:str|None;retryable:bool
 @classmethod
 def from_stage_result(cls,r:StageResult)->"StageResultSummary":
  return cls(r.stage_id,r.stage_name,r.status.value,max(0,(r.completed_at-r.started_at).total_seconds()),len(r.warnings),0,r.message,getattr(r,"required_stage",True),getattr(r,"stage_version","1.0"),getattr(r,"records_processed",None),getattr(r,"failure_code",None),getattr(r,"retryable",False))
@dataclass(frozen=True,slots=True)
class PipelineRunSummary:
 pipeline_run_id:str;job_id:str;job_revision:str;validation_run_id:str|None;approval_reference:str|None;pipeline_state:str;current_or_final_stage_id:str|None;current_or_final_stage_name:str|None;started_at:datetime;completed_at:datetime;duration_seconds:float;warning_count:int;error_count:int;failure_summary:str|None;pipeline_version:str;is_current:bool;created_at:datetime;updated_at:datetime;stage_summaries:tuple[StageResultSummary,...]
 @classmethod
 def from_pipeline_run(cls,r:PipelineRun,is_current:bool=False)->"PipelineRunSummary":
  stages=tuple(StageResultSummary.from_stage_result(x) for x in r.stages); last=stages[-1] if stages else None
  return cls(r.run_id,r.job_id,getattr(r,"job_revision","default"),getattr(r,"validation_run_id",None),getattr(r,"approval_reference",None),r.status.value,last.stage_id if last else None,last.stage_name if last else None,r.started_at,r.completed_at,max(0,(r.completed_at-r.started_at).total_seconds()),r.warning_count,r.error_count,next((x.message for x in stages if x.error_count),None),r.pipeline_version,is_current,r.started_at,r.completed_at,stages)
class PipelineRepository:
 def __init__(self)->None:self._runs:dict[str,PipelineRun]={};self._order:list[str]=[];self._summaries:dict[str,PipelineRunSummary]={}
 def save_run(self,r:PipelineRun)->None:
  if not r.run_id:raise InvalidPipelineRunError("Missing run ID")
  if r.run_id in self._runs:raise DuplicatePipelineRunError(r.run_id)
  self._runs[r.run_id]=r;self._order.append(r.run_id);self._summaries[r.run_id]=PipelineRunSummary.from_pipeline_run(r)
 def update_run(self,r:PipelineRun)->None:
  if r.run_id not in self._runs:raise PipelineRunNotFoundError(r.run_id)
  self._runs[r.run_id]=r;self._summaries[r.run_id]=PipelineRunSummary.from_pipeline_run(r,self._summaries[r.run_id].is_current)
 def get_run(self,i:str)->PipelineRun:
  if i not in self._runs:raise PipelineRunNotFoundError(i)
  return self._runs[i]
 def list_runs(self)->tuple[PipelineRun,...]:return tuple(self._runs[x] for x in self._order)
 def list_runs_for_job(self,j:str)->tuple[PipelineRun,...]:return tuple(x for x in self.list_runs() if x.job_id==j)
 def get_latest_run(self,j:str)->PipelineRun|None:return next(reversed(self.list_runs_for_job(j)),None)
 def get_latest_run_for_revision(self,j:str,rev:str)->PipelineRun|None:return next((x for x in reversed(self.list_runs_for_job(j)) if getattr(x,"job_revision","default")==rev),None)
 def create_summary(self,r:PipelineRun,is_current:bool=False)->PipelineRunSummary:return PipelineRunSummary.from_pipeline_run(r,is_current)
 def list_summaries(self)->tuple[PipelineRunSummary,...]:return tuple(self._summaries[x] for x in self._order)
 def list_summaries_for_job(self,j:str)->tuple[PipelineRunSummary,...]:return tuple(x for x in self.list_summaries() if x.job_id==j)
 def get_latest_summary(self,j:str)->PipelineRunSummary|None:return next(reversed(self.list_summaries_for_job(j)),None)
 def get_latest_summary_for_revision(self,j:str,rev:str)->PipelineRunSummary|None:return next((x for x in reversed(self.list_summaries_for_job(j)) if x.job_revision==rev),None)
 def mark_job_revision_current(self,j:str,rev:str)->None:
  matches=[x for x in self._order if self._summaries[x].job_id==j]
  for i in matches:self._summaries[i]=PipelineRunSummary.from_pipeline_run(self._runs[i],False)
  latest=self.get_latest_run_for_revision(j,rev)
  if latest:self._summaries[latest.run_id]=PipelineRunSummary.from_pipeline_run(latest,True)
 def enforce_retention(self,limit:int)->None:
  if isinstance(limit,bool) or not isinstance(limit,int) or limit<=0:raise InvalidRetentionLimitError()
  while len(self._order)>limit:
   i=self._order.pop(0);del self._runs[i];del self._summaries[i]
 def clear(self)->None:self._runs.clear();self._order.clear();self._summaries.clear()
