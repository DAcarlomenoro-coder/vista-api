"""Pure serializer for MetadataSchema -> canonical JSON text.

Independent of reporting/json_exporter.py -- metadata schema export and
validation report export are unrelated domains. This mirrors the same
recursive-dataclass-to-JSON approach with its own implementation, producing
exactly the shape MetadataLoader.load_definition() already expects to read.
"""

from __future__ import annotations

import dataclasses
import json
from enum import Enum
from typing import Any

from metadata.metadata_model import MetadataSchema


def _serialize(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {field.name: _serialize(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, tuple):
        return [_serialize(item) for item in value]
    return value


def to_json(schema: MetadataSchema) -> str:
    """Return schema as canonical JSON text, round-trippable via MetadataLoader."""
    return json.dumps(_serialize(schema), indent=2)
