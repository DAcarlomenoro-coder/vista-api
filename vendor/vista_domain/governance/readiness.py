"""GUI-independent ETL gate."""
from models.approval_decision import ApprovalDecision, DecisionStatus
def is_etl_ready(decision: ApprovalDecision|None, stale: bool) -> bool:
    return bool(decision and not stale and decision.status in {DecisionStatus.APPROVED,DecisionStatus.APPROVED_WITH_WARNINGS,DecisionStatus.OVERRIDDEN_APPROVAL})
