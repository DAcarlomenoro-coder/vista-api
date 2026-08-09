"""Makes the VISTA Desktop (ESIP) domain packages importable and their data
root resolvable, without copying or modifying a single line of that
project's own logic.

Two independent mechanisms can put the domain packages (metadata/,
profiles/, validation/, governance/, pipeline/, models/, reporting/,
ingestion/, services/) on sys.path: PYTHONPATH (set directly in the
Dockerfile for the vendored production deployment) and/or
VISTA_DESKTOP_PATH (this module's own sys.path insert, primarily for local
dev against the sibling Desktop checkout). Either is sufficient for bare
`import governance` to succeed.

VISTA_DESKTOP_PATH is not just an import-path convenience, though: several
adapters (metadata, datasets) also use it directly as a *filesystem* root
to load config/app_settings.json, metadata/profile definitions, and
reference data (see adapters/metadata.py's get_shared_governance_policy()).
That resolution is unaffected by PYTHONPATH -- so a container can have the
domain packages importable while VISTA_DESKTOP_PATH still points at a
directory that doesn't exist, and every business endpoint will fail with a
ConfigurationError despite `import governance` succeeding. This module's
desktop_domain_is_importable() checks both, precisely so that failure mode
is caught rather than masked.
"""

from __future__ import annotations

import sys

from vista_api.config import get_settings


def ensure_desktop_domain_importable() -> None:
    """Insert the configured VISTA Desktop project root onto sys.path, if it
    exists. A no-op when it doesn't -- the vendored production deployment
    already provides the domain packages via PYTHONPATH regardless of
    whether this succeeds, so a missing/misconfigured VISTA_DESKTOP_PATH is
    not fatal to importability by itself (see desktop_domain_is_importable()
    for why it is still checked for the data-root concern).
    """
    desktop_path = get_settings().vista_desktop_path
    path_str = str(desktop_path)
    if desktop_path.is_dir() and path_str not in sys.path:
        sys.path.insert(0, path_str)


def desktop_domain_is_importable() -> bool:
    """Confirm the Desktop's domain layer is actually usable end-to-end in
    this environment: the packages import (via VISTA_DESKTOP_PATH and/or
    PYTHONPATH) AND the governance config + reference data resolve from the
    configured vista_desktop_path -- exactly what every business endpoint
    (metadata, profiles, validation, dashboard) needs at request time.
    Import success alone is not a reliable health signal once PYTHONPATH is
    in play: it can be true while vista_desktop_path is still wrong, in
    which case those endpoints would 500 despite this returning True.
    """
    ensure_desktop_domain_importable()
    try:
        import metadata.metadata_loader  # noqa: F401
        from app.config_loader import load_application_settings
    except ImportError:
        return False

    try:
        load_application_settings(get_settings().vista_desktop_path)
    except Exception:
        return False
    return True
