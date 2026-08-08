"""FastAPI dependency-injection providers.

Routers depend on these functions (via Depends(...)) rather than
constructing settings/session state themselves -- keeps every router a thin
translation layer, per the approved WEB-001 boundary.
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import Header, Request, Response

from vista_api.config import get_settings
from vista_api.session_manager import SessionManager, SessionRecord

_SESSION_HEADER = get_settings().session_header_name


@lru_cache
def get_session_manager() -> SessionManager:
    """Return the process-wide SessionManager (constructed once)."""
    return SessionManager(ttl_seconds=get_settings().session_ttl_seconds)


def get_current_session(
    request: Request,
    response: Response,
    session_id: str | None = Header(default=None, alias=_SESSION_HEADER),
) -> SessionRecord:
    """Resolve the caller's session from the configured header, creating a
    new one if the header is absent or the referenced session has expired.

    Echoes the resolved/created session id back on the response header so a
    caller that never sent one (its first request) can capture it and send
    it on every subsequent request -- without this, a session created here
    would be undiscoverable and the model would be unusable over real HTTP.

    Also stashes it on request.state: when the endpoint raises HTTPException,
    FastAPI builds an entirely new Response for the error and never sees this
    one's headers, so the global exception handler (main.py) re-attaches the
    session header itself by reading request.state -- otherwise a session
    whose very first request happens to 404/400/etc would never receive an
    id at all.
    """
    manager = get_session_manager()
    record = manager.get(session_id) if session_id else None
    if record is None:
        record = manager.create()
    response.headers[_SESSION_HEADER] = record.session_id
    request.state.session_id = record.session_id
    return record
