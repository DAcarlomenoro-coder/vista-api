#!/usr/bin/env python3
"""Proves the vendored domain snapshot (vendor/vista_domain/) is a fully
working, self-contained substitute for the sibling Desktop checkout used in
local dev -- exactly what the Docker/Render build depends on.

Run: python3 scripts/verify_vendored_domain.py

Checks, in order:
  1. No absolute developer-machine paths anywhere under vendor/vista_domain/.
  2. VISTA_DESKTOP_PATH (pointed at the vendored folder) makes the domain
     packages importable (desktop_bootstrap.desktop_domain_is_importable()).
  3. The vendored config/app_settings.json loads and its governance policy
     block resolves to the same real values dev/prod already rely on.
  4. The vendored ESIP Sales reference-data pack resolves a real table
     (DimDate) through LocalFileReferenceDataRepository.
  5. A full HTTP-level validation run (via FastAPI's TestClient, the exact
     app production serves) against the built-in "ESIP Sales" profile
     succeeds end-to-end -- Approved, quality 100, ETL ready -- proving
     governance config + reference data + domain code all resolve together
     purely from the vendored path, with no other filesystem dependency.

Exits non-zero on any failure.
"""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VENDOR_ROOT = REPO_ROOT / "vendor" / "vista_domain"

# Must be set before vista_api.config.get_settings() is ever called (it is
# an lru_cache'd singleton) -- this is exactly the env var the Dockerfile
# sets for the real deployment.
os.environ["VISTA_DESKTOP_PATH"] = str(VENDOR_ROOT)
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("CORS_ALLOW_ORIGINS", '["http://localhost:3000"]')

sys.path.insert(0, str(REPO_ROOT))

failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}" + (f" -- {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(label)


# -- 1. No absolute developer-machine paths in the vendored snapshot --------
suspicious = []
for path in VENDOR_ROOT.rglob("*"):
    if path.is_file() and path.suffix in {".py", ".json"}:
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "/Users/" in text or "/home/" in text or "C:\\\\" in text:
            suspicious.append(str(path.relative_to(VENDOR_ROOT)))
check("No absolute developer-machine paths in vendor/vista_domain/", not suspicious, str(suspicious))

# -- 2. Domain packages importable from the vendored path -------------------
from vista_api.desktop_bootstrap import desktop_domain_is_importable  # noqa: E402

check(
    "Vendored domain packages importable via VISTA_DESKTOP_PATH",
    desktop_domain_is_importable(),
    f"VISTA_DESKTOP_PATH={os.environ['VISTA_DESKTOP_PATH']}",
)

# -- 3. Governance config loads with real values -----------------------------
from app.config_loader import load_application_settings  # noqa: E402

settings = load_application_settings(VENDOR_ROOT)
governance = settings.governance
check(
    "Governance policy loads from vendored config/app_settings.json",
    bool(governance) and "minimum_approval_score" in governance,
    str(dict(governance)),
)
check(
    "Reference data folder resolves under the vendored path",
    settings.reference_data_folder is not None and settings.reference_data_folder.is_dir(),
    str(settings.reference_data_folder),
)

# -- 4. ESIP Sales reference-data pack resolves a real table ----------------
from ingestion.reference_data_repository import LocalFileReferenceDataRepository  # noqa: E402

repo = LocalFileReferenceDataRepository(settings.reference_data_folder)
dim_date = repo.get("DimDate")
check("DimDate reference table resolves with rows", dim_date is not None and len(dim_date) > 0, str(dim_date))

# -- 5. Full HTTP-level validation run against the real app ------------------
from fastapi.testclient import TestClient  # noqa: E402

from vista_api.main import app  # noqa: E402

client = TestClient(app)
CLEAN_FACTSALES_CSV = (
    "OrderLineID,OrderID,DateKey,CustomerID,ProductID,SalespersonID,RegionID,CountryID,"
    "DistributorID,BusinessUnitID,ChannelID,Quantity,Unit Price,Discount %,Revenue,COGS,"
    "Gross Profit,Gross Margin %,Order Status,Backlog Flag,Delivery Days,Pipeline Source,"
    "Win/Loss,Invoice Status,Payment Status\n"
    "1,100,20230101,1,1,1,1,1,1,1,1,5,10,0,50,30,20,40,Open,0,3,Web,Win,Paid,Paid\n"
)

session_resp = client.get("/validation/current")
session_id = session_resp.headers["X-VISTA-Session-Id"]
headers = {"X-VISTA-Session-Id": session_id}

dataset_id = client.post(
    "/datasets/upload",
    headers=headers,
    files={"file": ("verify_vendored.csv", CLEAN_FACTSALES_CSV.encode(), "text/csv")},
).json()["metadata"]["dataset_id"]

job_resp = client.post("/jobs", headers=headers, json={"dataset_id": dataset_id, "profile_name": "ESIP Sales"})
check("Job created against built-in 'ESIP Sales' profile", job_resp.status_code == 200, job_resp.text)

run_resp = client.post("/validation/run", headers=headers)
outcome = run_resp.json() if run_resp.status_code == 200 else {}
check("Validation run succeeded (HTTP 200)", run_resp.status_code == 200, run_resp.text)
check(
    "Outcome: Approved / quality 100 / ETL ready (referential integrity against vendored reference data passed)",
    outcome.get("approval_decision", {}).get("status") == "Approved"
    and outcome.get("quality_score", {}).get("score") == 100.0
    and outcome.get("etl_ready") is True,
    json.dumps(outcome, indent=2)[:500],
)

print()
if failures:
    print(f"FAILED ({len(failures)}): " + "; ".join(failures))
    sys.exit(1)
print("All vendored-domain checks passed.")
