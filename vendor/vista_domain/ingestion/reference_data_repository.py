"""Resolve logical reference-dataset names to immutable DataFrames.

Business Profiles identify logical datasets only, never physical locations
(Architectural Invariant 009). A concrete repository is the one place a
physical location is introduced, and it is configured through
ApplicationSettings -- never hardcoded here or inside any validator.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

import pandas as pd

from ingestion.exceptions import ReferenceDataError


class ReferenceDataRepository(Protocol):
    """Resolve a logical reference-dataset name to an immutable DataFrame."""

    def get(self, dataset_name: str) -> pd.DataFrame:
        """Return the named reference dataset, or raise ReferenceDataError clearly."""


class NullReferenceDataRepository:
    """Safe default when no reference-data source is configured.

    Fails clearly, and only when a profile actually configures a referential
    integrity rule -- imposes no cost on the many profiles that never use
    this capability.
    """

    def get(self, dataset_name: str) -> pd.DataFrame:
        raise ReferenceDataError(f"No reference-data repository is configured; cannot resolve '{dataset_name}'.")


class LocalFileReferenceDataRepository:
    """Resolve logical dataset names to CSV files under a configured root directory.

    The root directory comes from ApplicationSettings.reference_data_folder,
    resolved by the composition root -- this class never reads a
    machine-specific path itself. Resolved frames are cached for this
    repository instance's lifetime; reference data is treated as immutable.
    """

    def __init__(self, root_directory: Path) -> None:
        self._root_directory = root_directory
        self._cache: dict[str, pd.DataFrame] = {}

    def get(self, dataset_name: str) -> pd.DataFrame:
        if dataset_name in self._cache:
            return self._cache[dataset_name]
        path = self._root_directory / f"{dataset_name}.csv"
        try:
            frame = pd.read_csv(path)
        except (OSError, pd.errors.ParserError) as error:
            raise ReferenceDataError(f"Unable to load reference dataset '{dataset_name}' from '{path}'.") from error
        self._cache[dataset_name] = frame
        return frame
