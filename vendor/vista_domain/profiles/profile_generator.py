"""Pure function: convert a MetadataSchema into a draft BusinessProfile.

Only structural facts already declared on the schema are copied across --
never invents rule IDs, severities, business rules, cross-column rules,
referential-integrity rules, or any downstream (governance/ETL/warehouse/
Power BI) configuration. The source MetadataSchema is never mutated: only
its immutable tuples are read to copy plain strings into a new ProfileDraft.
"""

from __future__ import annotations

from metadata.metadata_model import MetadataSchema
from profiles.profile_draft import ProfileDraft


def generate_profile_draft(schema: MetadataSchema) -> ProfileDraft:
    """Build a ProfileDraft from a MetadataSchema's own declared structure.

    Mapping (schema.columns' declared order is preserved throughout):
    - expected_headers <- schema.expected_headers (direct passthrough)
    - duplicate_columns <- schema.key_columns (direct passthrough)
    - required_columns <- names of columns where column.required is True
    - missing_value_columns <- names of columns where column.nullable is False
    - expected_data_types <- {column.name: column.data_type for every column}
    """
    draft = ProfileDraft(name=schema.name, generated_from_schema=schema.name)
    draft.expected_headers = list(schema.expected_headers)
    draft.duplicate_columns = list(schema.key_columns)
    for column in schema.columns:
        if column.required:
            draft.required_columns.append(column.name)
        if not column.nullable:
            draft.missing_value_columns.append(column.name)
        draft.expected_data_types[column.name] = column.data_type
    draft._original = draft.build()  # snapshot for restore()
    draft.mark_clean()
    return draft
