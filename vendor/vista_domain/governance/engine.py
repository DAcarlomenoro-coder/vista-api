"""Automated and controlled governance decisions."""
from __future__ import annotations
from datetime import datetime, timezone
from models.approval_decision import ApprovalDecision, DecisionStatus
from models.data_quality_score import DataQualityScore
from models.processing_job import ProcessingJob
from models.validation_result import ValidationRun

class GovernanceEngine:
 def evaluate(self, job:ProcessingJob, run:ValidationRun, score:DataQualityScore, policy:dict[str,object]) -> ApprovalDecision:
  min_score=float(policy.get("minimum_approval_score",85)); warning_ok=bool(policy.get("allow_approval_with_warnings",True)); max_warn=int(policy.get("maximum_warning_count",10))
  if score.critical_error_count or run.error_count: state,reason=DecisionStatus.REJECTED,"Validation errors or critical findings prevent approval."
  elif score.score< float(policy.get("manual_review_minimum_score",70)): state,reason=DecisionStatus.REJECTED,"Quality score is below the rejection threshold."
  elif score.score<min_score or run.warning_count>max_warn: state,reason=DecisionStatus.REVIEW_REQUIRED,"Manual governance review is required."
  elif run.warning_count and warning_ok: state,reason=DecisionStatus.APPROVED_WITH_WARNINGS,"No errors; quality and warning policy permit ETL."
  else: state,reason=DecisionStatus.APPROVED,"Validation passed and quality meets policy."
  return ApprovalDecision(state,reason,job.job_id,run.started_at.isoformat(),score,run.error_count,run.warning_count,score.critical_error_count,datetime.now(timezone.utc))
 def override(self, decision:ApprovalDecision, approve:bool, reviewer:str, reason:str, notes:str|None=None)->ApprovalDecision:
  if not reviewer.strip() or not reason.strip(): raise ValueError("Reviewer name and override reason are required.")
  return ApprovalDecision(DecisionStatus.OVERRIDDEN_APPROVAL if approve else DecisionStatus.OVERRIDDEN_REJECTION,reason,decision.job_id,decision.validation_reference,decision.quality_score,decision.error_count,decision.warning_count,decision.critical_error_count,datetime.now(timezone.utc),"manual override",reviewer,notes,True,reason)
