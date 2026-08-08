"""In-memory, per-session state store.

Each web session owns its own ProcessingService instance -- one instance
shared across domains (metadata AND profiles), since Desktop itself ties
one MetadataSchemaRegistry and one ProfileRegistry to a single
ProcessingService -- plus its own metadata SchemaDrafts and profile
ProfileDrafts, each keyed by a server-generated draft id. This module never
imports the Desktop domain packages itself -- it only holds references
(typed via TYPE_CHECKING so static analysis stays accurate without a hard
runtime import here); the adapters that construct/use those objects live in
vista_api/adapters/.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ingestion.file_loader import DatasetLoadResult
    from metadata.schema_draft import SchemaDraft
    from profiles.profile_draft import ProfileDraft
    from services.processing_service import ProcessingService


@dataclass
class SessionRecord:
    """One web session's lifecycle metadata plus its isolated domain state."""

    session_id: str
    created_at: datetime
    last_accessed_at: datetime
    metadata_service: "ProcessingService | None" = None  # shared: also used by the profiles/datasets/jobs routers' adapters
    metadata_drafts: dict[str, "SchemaDraft"] = field(default_factory=dict)
    profile_drafts: dict[str, "ProfileDraft"] = field(default_factory=dict)
    # WEB-007: uploaded-but-not-yet-jobbed datasets, keyed by a server-generated
    # dataset id. The active job itself lives on metadata_service's own
    # SessionState (Desktop's existing single-active-job model) -- this dict
    # only bridges "uploaded" to "turned into a job".
    uploaded_datasets: dict[str, "DatasetLoadResult"] = field(default_factory=dict)


class SessionManager:
    """Thread-safe, in-memory, TTL-based session store.

    Demo-safe only: sessions live for the process's lifetime (or until
    idle-expired), never persisted to disk or a database. A server restart
    or redeploy drops every session -- an explicit, documented limitation
    (see WEB-001 Risk #2), not an oversight.
    """

    def __init__(self, ttl_seconds: int) -> None:
        self._ttl_seconds = ttl_seconds
        self._sessions: dict[str, SessionRecord] = {}
        self._lock = threading.Lock()

    def create(self) -> SessionRecord:
        """Create and register a new session; returns its record."""
        now = datetime.now(timezone.utc)
        record = SessionRecord(session_id=str(uuid.uuid4()), created_at=now, last_accessed_at=now)
        with self._lock:
            self._sessions[record.session_id] = record
        return record

    def get(self, session_id: str) -> SessionRecord | None:
        """Return the session if it exists and has not expired, touching its
        last-accessed time. Evicts it first if it has already expired."""
        with self._lock:
            record = self._sessions.get(session_id)
            if record is None:
                return None
            if self._is_expired(record):
                del self._sessions[session_id]
                return None
            record.last_accessed_at = datetime.now(timezone.utc)
            return record

    def evict_expired(self) -> int:
        """Remove every expired session; returns how many were removed."""
        with self._lock:
            expired_ids = [sid for sid, record in self._sessions.items() if self._is_expired(record)]
            for sid in expired_ids:
                del self._sessions[sid]
            return len(expired_ids)

    def _is_expired(self, record: SessionRecord) -> bool:
        age = (datetime.now(timezone.utc) - record.last_accessed_at).total_seconds()
        return age > self._ttl_seconds

    def __len__(self) -> int:
        with self._lock:
            return len(self._sessions)
