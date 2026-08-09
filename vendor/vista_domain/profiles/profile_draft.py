"""Mutable, session-scoped draft builder for BusinessProfile.

BusinessProfile remains immutable; ProfileDraft is the only mutable
container, and build() is the sole path back to the real, unchanged model.
Never persisted -- purely an in-memory generation/editing aid.
"""

from __future__ import annotations

from profiles.profile_loader import ProfileError
from profiles.profile_model import BusinessProfile


class ProfileDraftError(ProfileError):
    """Raised for invalid ProfileDraft operations (e.g. duplicate column names)."""


class ProfileDraft:
    """Mutable builder for one BusinessProfile's structural fields.

    Only edits the five structural categories a MetadataSchema can honestly
    produce -- business_rules, cross_column_rules,
    referential_integrity_rules, etl_mappings, warehouse_mappings, and
    powerbi_model_configuration are never editable here. They default to
    BusinessProfile's own defaults for a brand-new/generated draft, but when
    a draft is loaded from an existing profile (e.g. an imported one) their
    values are carried through unchanged by build() -- never silently
    discarded just because this Designer has no editor for them. Tracks
    whether it has unsaved changes, and remembers the profile it was
    generated/loaded from so edits can be discarded via restore().
    """

    def __init__(self, name: str = "", generated_from_schema: str | None = None) -> None:
        self.name = name
        self.generated_from_schema = generated_from_schema
        self.required_columns: list[str] = []
        self.expected_headers: list[str] = []
        self.duplicate_columns: list[str] = []
        self.missing_value_columns: list[str] = []
        self.expected_data_types: dict[str, str] = {}
        self.business_rules: tuple[dict[str, object], ...] = ()
        self.cross_column_rules: tuple[dict[str, object], ...] = ()
        self.referential_integrity_rules: tuple[dict[str, object], ...] = ()
        self.etl_mappings: dict[str, object] | None = None
        self.warehouse_mappings: dict[str, object] | None = None
        self.powerbi_model_configuration: dict[str, object] | None = None
        self._dirty = False
        self._original: BusinessProfile | None = None

    @property
    def is_dirty(self) -> bool:
        return self._dirty

    def mark_clean(self) -> None:
        self._dirty = False

    def _mark_dirty(self) -> None:
        self._dirty = True

    @classmethod
    def from_profile(cls, profile: BusinessProfile) -> "ProfileDraft":
        """Create a detached mutable copy -- never touches the source profile.

        Works identically whether the source is a freshly generated profile
        or any other already-registered session profile: metadata_schema_name
        (the existing BusinessProfile field carrying generator provenance)
        becomes generated_from_schema on the draft.
        """
        draft = cls(name=profile.name, generated_from_schema=profile.metadata_schema_name)
        draft._load_from(profile)
        draft._original = profile
        draft.mark_clean()
        return draft

    def _load_from(self, profile: BusinessProfile) -> None:
        self.required_columns = list(profile.required_columns)
        self.expected_headers = list(profile.expected_headers)
        self.duplicate_columns = list(profile.duplicate_columns)
        self.missing_value_columns = list(profile.missing_value_columns)
        self.expected_data_types = dict(profile.expected_data_types or {})
        self.business_rules = tuple(profile.business_rules)
        self.cross_column_rules = tuple(profile.cross_column_rules)
        self.referential_integrity_rules = tuple(profile.referential_integrity_rules)
        self.etl_mappings = dict(profile.etl_mappings) if profile.etl_mappings is not None else None
        self.warehouse_mappings = dict(profile.warehouse_mappings) if profile.warehouse_mappings is not None else None
        self.powerbi_model_configuration = dict(profile.powerbi_model_configuration) if profile.powerbi_model_configuration is not None else None

    def restore(self) -> None:
        """Reset the five editable structural fields back to the original
        generated/loaded profile, and mark the draft clean again."""
        if self._original is None:
            raise ProfileDraftError("No original generated profile to restore from.")
        self._load_from(self._original)
        self.mark_clean()

    # -- required columns ---------------------------------------------------

    def add_required_column(self, name: str) -> None:
        if name in self.required_columns:
            raise ProfileDraftError(f"'{name}' is already a required column.")
        self.required_columns.append(name)
        self._mark_dirty()

    def remove_required_column(self, name: str) -> None:
        if name not in self.required_columns:
            raise ProfileDraftError(f"'{name}' is not a required column.")
        self.required_columns.remove(name)
        self._mark_dirty()

    # -- duplicate columns ----------------------------------------------------

    def add_duplicate_column(self, name: str) -> None:
        if name in self.duplicate_columns:
            raise ProfileDraftError(f"'{name}' is already a duplicate column.")
        self.duplicate_columns.append(name)
        self._mark_dirty()

    def remove_duplicate_column(self, name: str) -> None:
        if name not in self.duplicate_columns:
            raise ProfileDraftError(f"'{name}' is not a duplicate column.")
        self.duplicate_columns.remove(name)
        self._mark_dirty()

    # -- missing-value columns ------------------------------------------------

    def add_missing_value_column(self, name: str) -> None:
        if name in self.missing_value_columns:
            raise ProfileDraftError(f"'{name}' is already a missing-value column.")
        self.missing_value_columns.append(name)
        self._mark_dirty()

    def remove_missing_value_column(self, name: str) -> None:
        if name not in self.missing_value_columns:
            raise ProfileDraftError(f"'{name}' is not a missing-value column.")
        self.missing_value_columns.remove(name)
        self._mark_dirty()

    # -- expected headers -----------------------------------------------------

    def toggle_expected_header(self, name: str) -> None:
        """Add name if absent, remove it if present."""
        if name in self.expected_headers:
            self.expected_headers.remove(name)
        else:
            self.expected_headers.append(name)
        self._mark_dirty()

    # -- expected data types --------------------------------------------------

    def set_data_type(self, column: str, data_type: str) -> None:
        """Reassign an existing column's data type. Never adds a new column."""
        if column not in self.expected_data_types:
            raise ProfileDraftError(f"'{column}' has no configured data type to edit.")
        self.expected_data_types[column] = data_type
        self._mark_dirty()

    def build(self) -> BusinessProfile:
        """Compile the current draft into a real, immutable BusinessProfile.

        business_rules/cross_column_rules/referential_integrity_rules/
        etl_mappings/warehouse_mappings/powerbi_model_configuration are
        carried through unchanged from whatever this draft was loaded from
        (or BusinessProfile's own defaults, for a brand-new/generated
        draft) -- this Designer has no editor for them, but that must never
        mean they get silently dropped.
        """
        return BusinessProfile(
            name=self.name,
            required_columns=tuple(self.required_columns),
            expected_data_types=dict(self.expected_data_types),
            business_rules=self.business_rules,
            etl_mappings=self.etl_mappings,
            warehouse_mappings=self.warehouse_mappings,
            powerbi_model_configuration=self.powerbi_model_configuration,
            expected_headers=tuple(self.expected_headers),
            duplicate_columns=tuple(self.duplicate_columns),
            missing_value_columns=tuple(self.missing_value_columns),
            cross_column_rules=self.cross_column_rules,
            referential_integrity_rules=self.referential_integrity_rules,
            metadata_schema_name=self.generated_from_schema,
        )
