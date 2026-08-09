"""In-memory registry for session-imported metadata schemas only.

Never holds or enumerates built-in definitions -- those remain the sole
responsibility of MetadataLoader, which stays stateless.
"""

from __future__ import annotations

from metadata.metadata_loader import MetadataError
from metadata.metadata_model import MetadataSchema


class MetadataSchemaRegistry:
    """Session-scoped store for imported MetadataSchema objects."""

    def __init__(self) -> None:
        self._schemas: dict[str, MetadataSchema] = {}

    def register(self, schema: MetadataSchema, replace: bool = True) -> None:
        """Register an imported schema. Replaces an existing imported entry
        of the same name when replace=True (the default)."""
        if not replace and schema.name in self._schemas:
            raise MetadataError(f"An imported schema named '{schema.name}' is already registered.")
        self._schemas[schema.name] = schema

    def get(self, name: str) -> MetadataSchema:
        if name not in self._schemas:
            raise MetadataError(f"No imported metadata schema named '{name}' is registered.")
        return self._schemas[name]

    def list(self) -> tuple[str, ...]:
        return tuple(sorted(self._schemas))
