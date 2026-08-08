"""Pydantic request/response models.

Each DTO here mirrors an existing VISTA Desktop dataclass field-for-field
(see the approved WEB-001 boundary) -- this package defines only the
shared, cross-router DTOs (health, error envelope). Per-domain DTOs
(schema, profile, validation, report) are added alongside their routers in
later packages, not here.
"""
