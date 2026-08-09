"""In-memory registry for session-generated Business Profiles only.

Never persists anything and never touches profiles/definitions/ -- that
remains ProfileLoader's exclusive, unmodified responsibility.
"""

from __future__ import annotations

from profiles.profile_loader import ProfileError
from profiles.profile_model import BusinessProfile


class ProfileRegistry:
    """Session-scoped store for generated BusinessProfile objects."""

    def __init__(self) -> None:
        self._profiles: dict[str, BusinessProfile] = {}

    def register(self, profile: BusinessProfile, replace: bool = True) -> None:
        if not replace and profile.name in self._profiles:
            raise ProfileError(f"A session profile named '{profile.name}' is already registered.")
        self._profiles[profile.name] = profile

    def get(self, name: str) -> BusinessProfile:
        if name not in self._profiles:
            raise ProfileError(f"No session profile named '{name}' is registered.")
        return self._profiles[name]

    def list(self) -> tuple[str, ...]:
        return tuple(sorted(self._profiles))
