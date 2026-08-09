"""Reusable dataset structure metadata, independent of Business Profiles."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ColumnRole(StrEnum):
    KEY = "key"
    IDENTIFIER = "identifier"
    ATTRIBUTE = "attribute"
    MEASURE = "measure"
    DATE = "date"
    REFERENCE = "reference"
    DERIVED = "derived"
    UNCLASSIFIED = "unclassified"


@dataclass(frozen=True, slots=True)
class ColumnMetadata:
    """Physical/structural description of one column -- no business rules."""

    name: str
    data_type: str
    required: bool = True
    nullable: bool = True
    role: ColumnRole = ColumnRole.UNCLASSIFIED
    business_category: str | None = None
    aliases: tuple[str, ...] = ()
    description: str | None = None


@dataclass(frozen=True, slots=True)
class MetadataSchema:
    """A named, reusable, versioned description of one dataset's structure."""

    name: str
    version: str = "1.0"
    columns: tuple[ColumnMetadata, ...] = ()
    key_columns: tuple[str, ...] = ()
    expected_headers: tuple[str, ...] = ()
    description: str | None = None
