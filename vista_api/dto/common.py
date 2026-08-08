"""Shared, cross-router DTOs."""

from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness/readiness signal. Never exposes a filesystem path -- only a
    boolean confirming the Desktop domain packages import successfully."""

    status: str
    environment: str
    desktop_domain_importable: bool


class ErrorResponse(BaseModel):
    """Uniform error envelope every router returns on failure.

    detail carries a safe, curated message only -- routers must never place
    a raw exception's str() here unless that exception's own message is
    already a curated, user-safe domain message (matching the existing
    Desktop convention of never exposing raw internals).
    """

    error: str
    detail: str
