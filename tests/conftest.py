"""Shared test helpers. _new_session_id() is intentionally NOT shared here:
each router test file bootstraps via its own domain endpoint
(/metadata/schemas, /jobs/active, /dashboard, ...), so those bodies differ
by design and aren't duplication.
"""

from __future__ import annotations


def session_headers(session_id: str | None) -> dict[str, str]:
    return {"X-VISTA-Session-Id": session_id} if session_id else {}
