"""DEPLOY-002 incident: Render reported desktop_domain_importable=false
with PYTHONPATH correctly set to vendor/vista_domain, because a stale
dashboard-level VISTA_DESKTOP_PATH still pointed at the pre-vendoring
sibling path. That value is not just an import-path convenience -- several
adapters use it directly as the filesystem root for governance config,
metadata/profile definitions, and reference data (see
adapters/metadata.py's get_shared_governance_policy()), so PYTHONPATH
alone cannot substitute for it being correct.

These tests run in isolated subprocesses (module-level TestClient reuse
would hide the effect, since Settings() is process-wide and lru_cache'd)
to prove /health's desktop_domain_importable tracks the real, executable
state of the domain layer -- not just whether `import governance` succeeds.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VENDOR_ROOT = REPO_ROOT / "vendor" / "vista_domain"

_HEALTH_CHECK_SCRIPT = """
from fastapi.testclient import TestClient
from vista_api.main import app
print(TestClient(app).get("/health").json()["desktop_domain_importable"])
"""


def _run_health_check(vista_desktop_path: str) -> str:
    env = dict(os.environ)
    env["ENVIRONMENT"] = "production"
    env["PYTHONPATH"] = str(VENDOR_ROOT)
    env["VISTA_DESKTOP_PATH"] = vista_desktop_path
    env["CORS_ALLOW_ORIGINS"] = '["https://example.com"]'

    result = subprocess.run(
        [sys.executable, "-c", _HEALTH_CHECK_SCRIPT],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_health_is_false_when_vista_desktop_path_is_stale_even_with_pythonpath_set() -> None:
    """Reproduces the exact Render incident: PYTHONPATH correctly set, but
    VISTA_DESKTOP_PATH still points at the pre-vendoring sibling path that
    doesn't exist in the vendored deployment. `import governance` would
    succeed via PYTHONPATH alone, but governance config/reference data
    cannot resolve from a nonexistent data root, so this must report False
    -- a bare importability check would incorrectly report True here."""
    result = _run_health_check("/app/enterprise-sales-intelligence-platform-esip-you")
    assert result == "False"


def test_health_is_true_when_vista_desktop_path_matches_the_vendored_root() -> None:
    """The fix: VISTA_DESKTOP_PATH corrected to the same vendored root
    PYTHONPATH already points at -- governance config and reference data
    both resolve, so the domain layer is genuinely usable."""
    result = _run_health_check(str(VENDOR_ROOT))
    assert result == "True"
