"""Dashboard endpoint -- thin read/aggregation layer over existing session
state (SessionState.history, get_active_workspace(), pipeline summaries).
No validation, scoring, or governance value is recomputed here; see
vista_api/adapters/dashboard.py.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from vista_api.adapters import dashboard as domain
from vista_api.adapters import jobs as jobs_domain
from vista_api.deps import get_current_session
from vista_api.dto.dashboard import DashboardResponse
from vista_api.session_manager import SessionRecord

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardResponse)
def get_dashboard(session: SessionRecord = Depends(get_current_session)) -> DashboardResponse:
    service = jobs_domain.get_processing_service(session)
    return domain.build_dashboard(service)
