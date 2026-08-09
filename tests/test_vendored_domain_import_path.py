"""DEPLOY-002 fix: proves the vendored domain root
(vendor/vista_domain/) is importable purely through PYTHONPATH -- the
Dockerfile's runtime environment -- independent of this API's own
VISTA_DESKTOP_PATH sys.path bootstrap. This is the exact guarantee the
Render container needs at process start, before any vista_api module runs.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VENDOR_ROOT = REPO_ROOT / "vendor" / "vista_domain"

DOMAIN_MODULES = ("governance", "validation", "profiles", "metadata", "services")


def test_domain_packages_import_via_pythonpath_alone() -> None:
    """Spawns a clean subprocess with PYTHONPATH set to the vendored domain
    root and VISTA_DESKTOP_PATH deliberately pointed at a path that does not
    exist, proving the import succeeds without relying on vista_api's own
    sys.path bootstrap.
    """
    script = "; ".join(f"import {module}" for module in DOMAIN_MODULES) + "; print('IMPORT_OK')"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(VENDOR_ROOT)
    env["VISTA_DESKTOP_PATH"] = "/nonexistent/path/does-not-exist"

    result = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert "IMPORT_OK" in result.stdout


def test_domain_packages_are_not_importable_without_pythonpath_or_desktop_path() -> None:
    """Control case: with neither PYTHONPATH nor a valid VISTA_DESKTOP_PATH,
    the same imports fail -- confirming the previous test's success is
    actually caused by PYTHONPATH, not some other ambient sys.path entry.
    """
    script = "import governance"
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env["VISTA_DESKTOP_PATH"] = "/nonexistent/path/does-not-exist"

    result = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode != 0
    assert "ModuleNotFoundError" in result.stderr
