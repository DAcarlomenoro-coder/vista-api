from __future__ import annotations
from datetime import datetime,timezone
from pipeline.models import *
from governance.readiness import is_etl_ready
class PipelineOrchestrator:
 def evaluate_readiness(self,c:PipelineContext)->PipelineReadiness:
  s=c.session; reasons=[]; warnings=[]
  if not s.active_job: reasons.append("No active processing job.")
  if not s.validation_run: reasons.append("Validation has not run.")
  if s.validation_stale: reasons.append("Validation is stale.")
  if not s.approval_decision: reasons.append("Governance has not evaluated validation.")
  if not is_etl_ready(s.approval_decision,s.validation_stale): reasons.append("Effective governance decision does not allow ETL.")
  if s.approval_decision and s.approval_decision.status.value=="Approved with warnings": warnings.append("Approved with warnings.")
  return PipelineReadiness(not reasons,tuple(reasons),tuple(warnings),s.active_job.job_id if s.active_job else None,s.validation_run.started_at.isoformat() if s.validation_run else None,s.approval_decision.status.value if s.approval_decision else None,datetime.now(timezone.utc))
 def run(self,c:PipelineContext)->PipelineRun:
  now=datetime.now(timezone.utc); ready=self.evaluate_readiness(c)
  if not ready.ready: return PipelineRun(c.run_id,ready.job_id or "",PipelineStatus.BLOCKED,now,datetime.now(timezone.utc),(StageResult("validation","Validation prerequisite",StageStatus.BLOCKED,"; ".join(ready.blocking_reasons),now,datetime.now(timezone.utc)),),0,1)
  stages=[]
  for ident,name,msg in (("validation","Validation prerequisite","Current validation confirmed."),("governance","Governance prerequisite","ETL governance approval confirmed."),("etl","ETL placeholder","ETL execution is not implemented in Milestone B Phase 1."),("warehouse","Warehouse placeholder","Skipped: warehouse execution is not implemented."),("semantic","Semantic placeholder","Skipped: semantic generation is not implemented.")):
   stamp=datetime.now(timezone.utc); status=StageStatus.COMPLETED if ident in ("validation","governance","etl") else StageStatus.SKIPPED; stages.append(StageResult(ident,name,status,msg,stamp,datetime.now(timezone.utc),(msg,) if ident=="etl" else ()))
  return PipelineRun(c.run_id,ready.job_id or "",PipelineStatus.COMPLETED_WITH_WARNINGS,now,datetime.now(timezone.utc),tuple(stages),1,0)
