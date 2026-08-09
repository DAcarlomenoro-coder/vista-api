"""Load declarative business profiles from JSON definitions."""

from __future__ import annotations

import json
from pathlib import Path

from profiles.profile_model import BusinessProfile


class ProfileError(ValueError):
    """Raised when profile definitions are unavailable or malformed."""


_CROSS_COLUMN_OPERATIONS = ("add", "subtract", "multiply", "divide")
_CROSS_COLUMN_REQUIRED_KEYS = ("id", "result_column", "operation", "operands", "tolerance")


def _is_number(value: object) -> bool:
    """Return whether a raw JSON value is numeric, excluding bool (a bool is an int subtype)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_cross_column_rules(profile_name: str, rules: tuple[object, ...]) -> None:
    """Reject a profile clearly when any cross_column_rules entry is malformed.

    Runtime dataset conditions (missing dataset columns, nonnumeric values,
    null operands, zero division) are validated by CrossColumnValidator at
    execution time, not here -- this only checks the rule's own shape.
    """
    seen_ids: set[str] = set()
    for index, rule in enumerate(rules):
        label = f"profile '{profile_name}', cross_column_rules[{index}]"
        if not isinstance(rule, dict):
            raise ProfileError(f"{label} must be an object.")

        missing = [key for key in _CROSS_COLUMN_REQUIRED_KEYS if key not in rule]
        if missing:
            raise ProfileError(f"{label} is missing required keys: {', '.join(missing)}.")

        rule_id = rule["id"]
        if not isinstance(rule_id, str) or not rule_id.strip():
            raise ProfileError(f"{label} has an invalid 'id'; it must be a non-empty string.")
        if rule_id in seen_ids:
            raise ProfileError(f"profile '{profile_name}' has a duplicate cross_column_rules id: '{rule_id}'.")
        seen_ids.add(rule_id)

        if not isinstance(rule["result_column"], str):
            raise ProfileError(f"{label} ('{rule_id}') has an invalid 'result_column'; it must be a string.")

        if rule["operation"] not in _CROSS_COLUMN_OPERATIONS:
            raise ProfileError(f"{label} ('{rule_id}') has an unsupported 'operation': {rule['operation']!r}.")

        operands = rule["operands"]
        if (
            not isinstance(operands, (list, tuple))
            or len(operands) != 2
            or not all(isinstance(operand, str) for operand in operands)
        ):
            raise ProfileError(f"{label} ('{rule_id}') must have exactly two column-name string 'operands'.")

        tolerance = rule["tolerance"]
        if not _is_number(tolerance) or tolerance < 0:
            raise ProfileError(f"{label} ('{rule_id}') has an invalid 'tolerance'; it must be a non-negative number.")

        if "scale" in rule and not _is_number(rule["scale"]):
            raise ProfileError(f"{label} ('{rule_id}') has an invalid 'scale'; it must be a number.")


_REFERENTIAL_INTEGRITY_REQUIRED_KEYS = ("id", "source_column", "reference_dataset", "reference_column")


def _validate_referential_integrity_rules(profile_name: str, rules: tuple[object, ...]) -> None:
    """Reject a profile clearly when any referential_integrity_rules entry is malformed.

    Business Profiles identify logical datasets only, never physical
    locations (Architectural Invariant 009) -- 'reference_dataset' must be a
    plain logical name, not a filesystem path. Runtime dataset conditions
    (missing source/reference columns in the actual data, duplicate
    reference keys) are validated by ReferentialIntegrityValidator at
    execution time, not here.
    """
    seen_ids: set[str] = set()
    for index, rule in enumerate(rules):
        label = f"profile '{profile_name}', referential_integrity_rules[{index}]"
        if not isinstance(rule, dict):
            raise ProfileError(f"{label} must be an object.")

        missing = [key for key in _REFERENTIAL_INTEGRITY_REQUIRED_KEYS if key not in rule]
        if missing:
            raise ProfileError(f"{label} is missing required keys: {', '.join(missing)}.")

        rule_id = rule["id"]
        if not isinstance(rule_id, str) or not rule_id.strip():
            raise ProfileError(f"{label} has an invalid 'id'; it must be a non-empty string.")
        if rule_id in seen_ids:
            raise ProfileError(f"profile '{profile_name}' has a duplicate referential_integrity_rules id: '{rule_id}'.")
        seen_ids.add(rule_id)

        if not isinstance(rule["source_column"], str) or not rule["source_column"].strip():
            raise ProfileError(f"{label} ('{rule_id}') has an invalid 'source_column'; it must be a non-empty string.")

        reference_dataset = rule["reference_dataset"]
        if not isinstance(reference_dataset, str) or not reference_dataset.strip():
            raise ProfileError(f"{label} ('{rule_id}') has an invalid 'reference_dataset'; it must be a non-empty string.")
        if "/" in reference_dataset or "\\" in reference_dataset:
            raise ProfileError(
                f"{label} ('{rule_id}') has an invalid 'reference_dataset': '{reference_dataset}'. "
                "Business Profiles identify logical datasets only, never filesystem paths."
            )

        if not isinstance(rule["reference_column"], str) or not rule["reference_column"].strip():
            raise ProfileError(f"{label} ('{rule_id}') has an invalid 'reference_column'; it must be a non-empty string.")


class ProfileLoader:
    """Discover and load profile definitions without embedding rules in the UI."""

    def __init__(self, profile_folder: Path) -> None:
        self._definitions_folder = profile_folder / "definitions"

    def list_profiles(self) -> tuple[str, ...]:
        """Return names from available JSON definitions sorted for stable UI rendering."""
        profiles = tuple(self.load_definition(path).name for path in sorted(self._definitions_folder.glob("*.json")))
        if not profiles:
            raise ProfileError("No business profile definitions were found.")
        return profiles

    def load_profile(self, name: str) -> BusinessProfile:
        """Return a named profile or raise a safe domain error."""
        for path in self._definitions_folder.glob("*.json"):
            profile = self.load_definition(path)
            if profile.name == name:
                return profile
        raise ProfileError(f"Business profile '{name}' was not found.")

    @staticmethod
    def load_definition(path: Path) -> BusinessProfile:
        """Convert a single JSON definition to an extensible typed model."""
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            name = str(raw["name"])
            cross_column_rules = tuple(raw.get("cross_column_rules", []))
            referential_integrity_rules = tuple(raw.get("referential_integrity_rules", []))
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as error:
            raise ProfileError(f"Invalid business profile definition: {path.name}") from error

        _validate_cross_column_rules(name, cross_column_rules)
        _validate_referential_integrity_rules(name, referential_integrity_rules)

        try:
            return BusinessProfile(
                name=name,
                required_columns=tuple(str(value) for value in raw.get("required_columns", [])),
                expected_data_types=raw.get("expected_data_types"),
                business_rules=tuple(raw.get("business_rules", [])),
                etl_mappings=raw.get("etl_mappings"),
                warehouse_mappings=raw.get("warehouse_mappings"),
                powerbi_model_configuration=raw.get("powerbi_model_configuration"),
                expected_headers=tuple(str(value) for value in raw.get("expected_headers", [])),
                duplicate_columns=tuple(str(value) for value in raw.get("duplicate_columns", [])),
                missing_value_columns=tuple(str(value) for value in raw.get("missing_value_columns", [])),
                cross_column_rules=cross_column_rules,
                referential_integrity_rules=referential_integrity_rules,
                metadata_schema_name=raw.get("metadata_schema_name"),
            )
        except (KeyError, TypeError) as error:
            raise ProfileError(f"Invalid business profile definition: {path.name}") from error
