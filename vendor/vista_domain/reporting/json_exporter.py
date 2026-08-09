"""Serialize a ValidationReport to canonical, deterministic-order JSON.

JSON is the canonical export format: it includes report metadata (report_id,
generated_at, schema_version, platform_version, validation_run_id,
pipeline_run_id) plus validation, governance, pipeline, and findings --
the complete ValidationReport, unlike csv_exporter which exports findings only.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import datetime
from typing import Any

from reporting.report_model import ValidationReport


def _serialize(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {field.name: _serialize(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, tuple):
        return [_serialize(item) for item in value]
    return value


def to_json(report: ValidationReport) -> str:
    """Return the full canonical report as deterministic-key-order JSON text."""
    return json.dumps(_serialize(report), indent=2)
