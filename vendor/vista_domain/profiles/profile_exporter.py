"""Pure serializer for BusinessProfile -> canonical JSON text.

Independent of metadata/schema_exporter.py and reporting/json_exporter.py --
business profile export is its own domain. Mirrors the same
recursive-dataclass-to-JSON approach with its own implementation, producing
exactly the shape ProfileLoader.load_definition() already expects to read.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

from profiles.profile_model import BusinessProfile


def _serialize(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {field.name: _serialize(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, tuple):
        return [_serialize(item) for item in value]
    return value


def to_json(profile: BusinessProfile) -> str:
    """Return profile as canonical JSON text, round-trippable via ProfileLoader.load_definition()."""
    return json.dumps(_serialize(profile), indent=2)
