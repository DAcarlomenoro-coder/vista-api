"""WEB-010: report export endpoints -- thin translation over
services.processing_service.ProcessingService.export_validation_report().
Every check proven here is performed by Desktop code; this file proves the
API surface, temp-file cleanup, and that no filesystem path ever leaks.
"""

import json
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from vista_api.main import app

from tests.conftest import session_headers as _headers

client = TestClient(app)

_CSV = b"OrderID,Amount\n1,10\n2,20\n"


def _new_session_id() -> str:
    response = client.get("/reports/current")
    return response.headers["X-VISTA-Session-Id"]


def _prepare_and_validate(session_id: str, profile_name: str, required_columns: list[str] | None = None) -> None:
    payload = json.dumps({"name": profile_name, "required_columns": required_columns or ["OrderID"]}).encode("utf-8")
    client.post("/profiles/import", headers=_headers(session_id), files={"file": ("p.json", payload, "application/json")})
    dataset_id = client.post(
        "/datasets/upload", headers=_headers(session_id), files={"file": ("orders.csv", _CSV, "text/csv")}
    ).json()["metadata"]["dataset_id"]
    client.post("/jobs", headers=_headers(session_id), json={"dataset_id": dataset_id, "profile_name": profile_name})
    client.post("/validation/run", headers=_headers(session_id))


# -- 1. current report empty state ------------------------------------------

def test_current_report_empty_state() -> None:
    session_id = _new_session_id()

    response = client.get("/reports/current", headers=_headers(session_id))

    assert response.status_code == 200
    body = response.json()
    assert body["has_validation"] is False
    assert body["outcome"] is None
    assert body["available_formats"] == []


# -- 2. current report populated ---------------------------------------------

def test_current_report_populated() -> None:
    session_id = _new_session_id()
    _prepare_and_validate(session_id, "ReportProfile")

    response = client.get("/reports/current", headers=_headers(session_id))

    assert response.status_code == 200
    body = response.json()
    assert body["has_validation"] is True
    assert body["outcome"]["profile_name"] == "ReportProfile"
    assert set(body["available_formats"]) == {"json", "csv"}


# -- 3/5. json export + correct filename -------------------------------------

def test_json_export_returns_report_with_correct_filename() -> None:
    session_id = _new_session_id()
    _prepare_and_validate(session_id, "JsonExportProfile")

    response = client.post("/reports/export/json", headers=_headers(session_id))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment; filename=")
    assert disposition.endswith('.json"')
    assert "validation_report_" in disposition
    body = response.json()
    assert body["job"]["profile_name"] == "JsonExportProfile"


# -- 4/5. csv export + correct filename ---------------------------------------

def test_csv_export_returns_findings_with_correct_filename() -> None:
    session_id = _new_session_id()
    _prepare_and_validate(session_id, "CsvExportProfile")

    response = client.post("/reports/export/csv", headers=_headers(session_id))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    disposition = response.headers["content-disposition"]
    assert disposition.endswith('.csv"')
    assert "validator" in response.text.lower()


# -- no validation to export -------------------------------------------------

def test_export_with_no_validation_returns_404() -> None:
    session_id = _new_session_id()

    response = client.post("/reports/export/json", headers=_headers(session_id))

    assert response.status_code == 404


# -- 6. temporary files cleaned ------------------------------------------------

def test_temporary_export_directory_is_removed_after_export() -> None:
    session_id = _new_session_id()
    _prepare_and_validate(session_id, "CleanupProfile")

    created_dirs: list[str] = []
    original_mkdtemp = tempfile.mkdtemp

    def _tracking_mkdtemp(*args, **kwargs):
        path = original_mkdtemp(*args, **kwargs)
        created_dirs.append(path)
        return path

    tempfile.mkdtemp = _tracking_mkdtemp
    try:
        response = client.post("/reports/export/json", headers=_headers(session_id))
    finally:
        tempfile.mkdtemp = original_mkdtemp

    assert response.status_code == 200
    assert len(created_dirs) == 1
    assert not Path(created_dirs[0]).exists()


# -- 7. no filesystem paths exposed --------------------------------------------

def test_export_never_exposes_filesystem_paths() -> None:
    session_id = _new_session_id()
    _prepare_and_validate(session_id, "PathCheckProfile")

    response = client.post("/reports/export/json", headers=_headers(session_id))

    assert "/tmp" not in response.text
    assert "source_path" not in response.text
    assert "/tmp" not in response.headers["content-disposition"]


# -- session isolation --------------------------------------------------------

def test_session_isolation_for_reports() -> None:
    session_a = _new_session_id()
    session_b = _new_session_id()
    _prepare_and_validate(session_a, "IsolationProfile")

    response_a = client.get("/reports/current", headers=_headers(session_a))
    response_b = client.get("/reports/current", headers=_headers(session_b))

    assert response_a.json()["has_validation"] is True
    assert response_b.json()["has_validation"] is False


# -- ETL-001: ETL-ready XLSX export -------------------------------------------

def test_xlsx_export_with_no_validation_returns_404() -> None:
    session_id = _new_session_id()

    response = client.post("/reports/export/xlsx", headers=_headers(session_id))

    assert response.status_code == 404


def test_xlsx_export_of_rejected_outcome_returns_409() -> None:
    session_id = _new_session_id()
    # RequiredColumn "DoesNotExist" is absent from _CSV -- guarantees an
    # error finding and therefore a Rejected decision, never ETL Ready.
    _prepare_and_validate(session_id, "RejectedExportProfile", required_columns=["OrderID", "DoesNotExist"])

    current = client.get("/reports/current", headers=_headers(session_id)).json()
    assert current["outcome"]["approval_decision"]["status"] == "Rejected"

    response = client.post("/reports/export/xlsx", headers=_headers(session_id))

    assert response.status_code == 409
    assert "not currently approved for ETL handoff" in response.json()["detail"]


def test_xlsx_export_of_approved_etl_ready_outcome_succeeds_with_correct_filename() -> None:
    session_id = _new_session_id()
    _prepare_and_validate(session_id, "XlsxExportProfile")

    current = client.get("/reports/current", headers=_headers(session_id)).json()
    assert current["outcome"]["approval_decision"]["status"] == "Approved"
    assert current["outcome"]["etl_ready"] is True

    response = client.post("/reports/export/xlsx", headers=_headers(session_id))

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment; filename=")
    assert disposition.endswith('.xlsx"')
    assert "etl_ready_" in disposition


def test_xlsx_data_sheet_matches_the_exact_uploaded_dataset() -> None:
    import io

    import openpyxl

    session_id = _new_session_id()
    _prepare_and_validate(session_id, "XlsxDataFidelityProfile")

    response = client.post("/reports/export/xlsx", headers=_headers(session_id))
    workbook = openpyxl.load_workbook(io.BytesIO(response.content))

    assert workbook.sheetnames == ["Data", "Validation Summary", "Findings", "Metadata"]
    data_rows = list(workbook["Data"].iter_rows(values_only=True))
    assert data_rows[0] == ("OrderID", "Amount")
    assert data_rows[1] == (1, 10)
    assert data_rows[2] == (2, 20)

    summary = {row[0]: row[1] for row in workbook["Validation Summary"].iter_rows(min_row=2, values_only=True)}
    assert summary["Governance Decision"] == "Approved"
    assert summary["ETL Readiness"] == "Ready"


def test_xlsx_temporary_export_directory_is_removed_after_export() -> None:
    session_id = _new_session_id()
    _prepare_and_validate(session_id, "XlsxCleanupProfile")

    created_dirs: list[str] = []
    original_mkdtemp = tempfile.mkdtemp

    def _tracking_mkdtemp(*args, **kwargs):
        path = original_mkdtemp(*args, **kwargs)
        created_dirs.append(path)
        return path

    tempfile.mkdtemp = _tracking_mkdtemp
    try:
        response = client.post("/reports/export/xlsx", headers=_headers(session_id))
    finally:
        tempfile.mkdtemp = original_mkdtemp

    assert response.status_code == 200
    assert len(created_dirs) == 1
    assert not Path(created_dirs[0]).exists()


def test_xlsx_export_never_exposes_filesystem_paths() -> None:
    session_id = _new_session_id()
    _prepare_and_validate(session_id, "XlsxPathCheckProfile")

    response = client.post("/reports/export/xlsx", headers=_headers(session_id))

    assert "/tmp" not in response.headers["content-disposition"]
    assert b"/tmp" not in response.content
    assert b"/Users/" not in response.content


def test_xlsx_session_isolation() -> None:
    session_a = _new_session_id()
    session_b = _new_session_id()
    _prepare_and_validate(session_a, "XlsxIsolationProfile")

    response_a = client.post("/reports/export/xlsx", headers=_headers(session_a))
    response_b = client.post("/reports/export/xlsx", headers=_headers(session_b))

    assert response_a.status_code == 200
    assert response_b.status_code == 404  # session B has no active job/validation at all


def test_existing_json_export_still_works_unchanged() -> None:
    session_id = _new_session_id()
    _prepare_and_validate(session_id, "RegressionJsonProfile")

    response = client.post("/reports/export/json", headers=_headers(session_id))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")


def test_existing_csv_export_still_works_unchanged() -> None:
    session_id = _new_session_id()
    _prepare_and_validate(session_id, "RegressionCsvProfile")

    response = client.post("/reports/export/csv", headers=_headers(session_id))

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
