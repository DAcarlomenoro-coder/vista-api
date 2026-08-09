"""Framework-independent application status snapshot."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


def powerbi_configuration_status(
    pbix_path: Path | None, shared_output_path: Path | None, parallels_shared_folder: Path | None
) -> str:
    """Report readiness from configuration without connecting to Power BI."""
    return "Configured, not connected" if any((pbix_path, shared_output_path, parallels_shared_folder)) else "Not configured"


@dataclass(frozen=True, slots=True)
class ApplicationStatus:
    """Truthful operational state shown to the analyst."""

    application: str
    business_profile: str
    dataset: str
    validation: str = "Pending"
    etl: str = "Pending"
    warehouse: str = "Pending"
    powerbi: str = "Not configured"
    publish: str = "Pending"

    @classmethod
    def initial(cls, profile: str, powerbi: str) -> "ApplicationStatus":
        return cls("Ready", profile, "Not loaded", powerbi=powerbi)

    def loading(self) -> "ApplicationStatus":
        return self.__class__("Busy", self.business_profile, self.dataset, self.validation, self.etl, self.warehouse, self.powerbi, self.publish)

    def loaded(self) -> "ApplicationStatus":
        return self.__class__("Ready", self.business_profile, "Loaded", self.validation, self.etl, self.warehouse, self.powerbi, self.publish)

    def with_profile(self, profile: str) -> "ApplicationStatus":
        return self.__class__(self.application, profile, self.dataset, self.validation, self.etl, self.warehouse, self.powerbi, self.publish)

    def failed(self) -> "ApplicationStatus":
        return self.__class__("Error", self.business_profile, self.dataset, self.validation, self.etl, self.warehouse, self.powerbi, self.publish)
