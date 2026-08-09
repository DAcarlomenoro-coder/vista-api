"""Bounded, GUI-independent operational activity history."""

from __future__ import annotations

from collections import deque
from datetime import datetime


class ActivityLogBuffer:
    """Store timestamped safe events with a strict visible-entry limit."""

    def __init__(self, limit: int) -> None:
        self._entries: deque[str] = deque(maxlen=limit)

    @property
    def entries(self) -> tuple[str, ...]:
        """Return visible entries in chronological order."""
        return tuple(self._entries)

    def add(self, message: str) -> str:
        """Timestamp and retain a concise operational message."""
        entry = f"{datetime.now().astimezone().strftime('%H:%M:%S')} | {message}"
        self._entries.append(entry)
        return entry
