"""Makes the VISTA Desktop (ESIP) domain packages importable, without copying
or modifying a single line of that project.

Import this module before importing anything from metadata/, profiles/,
validation/, governance/, pipeline/, models/, reporting/, ingestion/, or
services/ -- it inserts the Desktop project's root onto sys.path exactly
once. It never imports app/ (the Desktop's CustomTkinter GUI) itself.
"""

from __future__ import annotations

import sys

from vista_api.config import get_settings


def ensure_desktop_domain_importable() -> bool:
    """Insert the configured VISTA Desktop project root onto sys.path if it
    is not already present. Returns whether the path exists on disk (the
    caller decides how to react to a missing/misconfigured path -- this
    function never raises for that case, since it is used by the health
    endpoint to report status, not to hard-fail startup).
    """
    desktop_path = get_settings().vista_desktop_path
    path_str = str(desktop_path)
    if path_str not in sys.path:
        sys.path.insert(0, path_str)
    return desktop_path.is_dir()


def desktop_domain_is_importable() -> bool:
    """Confirm the Desktop's domain layer is actually importable end-to-end,
    not just present on disk. Imports only a lightweight, dependency-free
    module (metadata.metadata_loader has no third-party imports) -- never
    imports app/ (the GUI) or anything requiring pandas/customtkinter, so
    this stays a cheap, side-effect-free readiness probe.
    """
    if not ensure_desktop_domain_importable():
        return False
    try:
        import metadata.metadata_loader  # noqa: F401
    except ImportError:
        return False
    return True
