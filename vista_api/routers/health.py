"""Liveness/readiness endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from vista_api.config import get_settings
from vista_api.desktop_bootstrap import desktop_domain_is_importable
from vista_api.dto.common import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        environment=settings.environment,
        desktop_domain_importable=desktop_domain_is_importable(),
    )
