"""WEB-008: validation/governance endpoints -- thin translation over
services.processing_service.ProcessingService.run_validation()/
store_validation_outcome()/clear_validation_state() and the existing
governance.readiness.is_etl_ready() gate. Every check proven here is
performed by Desktop code; this file proves the API surface, session
isolation, and that a business rejection is still an HTTP success.
"""

import json

from fastapi.testclient import TestClient

from vista_api.main import app

from tests.conftest import session_headers as _headers

client = TestClient(app)

_CLEAN_CSV = b"OrderID,Amount\n1,10\n2,20\n3,30\n"
_BAD_CSV = b"OrderID,Amount\n1,10\n1,20\n,30\n"  # duplicate OrderID '1' + one missing OrderID


def _new_session_id() -> str:
    response = client.get("/validation/current")
    return response.headers["X-VISTA-Session-Id"]


def _import_profile(session_id: str, name: str) -> None:
    payload = json.dumps({
        "name": name,
        "required_columns": ["OrderID", "Amount"],
        "duplicate_columns": ["OrderID"],
        "missing_value_columns": ["OrderID"],
        "expected_data_types": {"Amount": "number"},
    }).encode("utf-8")
    response = client.post("/profiles/import", headers=_headers(session_id), files={"file": ("p.json", payload, "application/json")})
    assert response.status_code == 200


def _prepare_job(session_id: str, profile_name: str, csv_bytes: bytes = _CLEAN_CSV) -> None:
    _import_profile(session_id, profile_name)
    dataset_id = client.post(
        "/datasets/upload", headers=_headers(session_id), files={"file": ("orders.csv", csv_bytes, "text/csv")}
    ).json()["metadata"]["dataset_id"]
    response = client.post("/jobs", headers=_headers(session_id), json={"dataset_id": dataset_id, "profile_name": profile_name})
    assert response.status_code == 200


# -- 9. no active job handled clearly ---------------------------------------

def test_run_with_no_active_job_returns_404() -> None:
    session_id = _new_session_id()

    response = client.post("/validation/run", headers=_headers(session_id))

    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


# -- 10. current-before-run handled clearly ---------------------------------

def test_current_before_run_returns_404() -> None:
    session_id = _new_session_id()
    _prepare_job(session_id, "CurrentBeforeRun")

    response = client.get("/validation/current", headers=_headers(session_id))

    assert response.status_code == 404


# -- 1/2/3/4/5/6/7. clean-data run: technical success, score, decision, ETL, pipeline, findings --

def test_clean_dataset_validation_succeeds_and_returns_full_outcome() -> None:
    session_id = _new_session_id()
    _prepare_job(session_id, "CleanRunProfile")

    response = client.post("/validation/run", headers=_headers(session_id))

    assert response.status_code == 200
    body = response.json()
    assert body["profile_name"] == "CleanRunProfile"
    assert body["validation_run"]["error_count"] == 0
    assert "score" in body["quality_score"]
    assert body["approval_decision"]["status"] in ("Approved", "Approved with warnings")
    assert body["etl_ready"] is True
    # _CLEAN_CSV has no duplicates/missing values/type mismatches against
    # CleanRunProfile, so warning_count is genuinely zero and pipeline_state
    # must say plain "Completed", not "Completed with warnings".
    assert body["pipeline_summary"]["pipeline_state"] == "Completed"

    # current now reflects the stored outcome
    current = client.get("/validation/current", headers=_headers(session_id))
    assert current.status_code == 200
    assert current.json()["job_id"] == body["job_id"]


# -- 8. rejected business outcome is still a technical success --------------

def test_bad_dataset_produces_findings_and_rejection_but_http_succeeds() -> None:
    session_id = _new_session_id()
    _prepare_job(session_id, "BadRunProfile", csv_bytes=_BAD_CSV)

    response = client.post("/validation/run", headers=_headers(session_id))

    assert response.status_code == 200  # technical success regardless of business outcome
    body = response.json()
    assert len(body["validation_run"]["results"]) > 0
    assert body["validation_run"]["error_count"] > 0
    assert body["quality_score"]["score"] < 100
    assert body["approval_decision"]["status"] == "Rejected"
    assert body["etl_ready"] is False
    assert body["pipeline_summary"]["pipeline_state"] != "Failed"  # Invariant 007: rejection != pipeline failure


# -- DEPLOY-002: schema/profile mismatch against a real built-in profile ----
# is an ordinary governance outcome, never an infrastructure 500 -----------

_MISMATCHED_ESIP_SALES_CSV = b"Product,Category,UnitPrice,UnitCost\nWidget,Hardware,10.5,4.25\nGadget,Hardware,20.0,9.0\n"


def test_dataset_with_columns_that_do_not_match_esip_sales_returns_200_not_500() -> None:
    """Reproduces the production incident: uploading a dataset whose columns
    share nothing with ESIP Sales's schema (e.g. a dimension export like
    DimProduct.csv, with none of FactSales's columns present) used to crash
    ReferentialIntegrityValidator with an unhandled
    ReferentialIntegrityConfigurationError the moment it reached the first
    referential-integrity rule (source_column 'DateKey' missing), which the
    router could only surface as a bare, unattributed 500. A schema/profile
    mismatch must produce an ordinary validation/governance outcome instead.
    """
    session_id = _new_session_id()
    dataset_id = client.post(
        "/datasets/upload",
        headers=_headers(session_id),
        files={"file": ("DimProduct.csv", _MISMATCHED_ESIP_SALES_CSV, "text/csv")},
    ).json()["metadata"]["dataset_id"]
    job_response = client.post(
        "/jobs", headers=_headers(session_id), json={"dataset_id": dataset_id, "profile_name": "ESIP Sales"}
    )
    assert job_response.status_code == 200  # matches the reported incident: job creation succeeds

    response = client.post("/validation/run", headers=_headers(session_id))

    assert response.status_code == 200  # was a bare 500 before the fix
    body = response.json()

    # Governance reflects the real mismatch: rejected, not ETL-ready.
    assert body["approval_decision"]["status"] not in ("Approved", "Approved with warnings")
    assert body["etl_ready"] is False
    # Invariant 007: a business rejection is never a pipeline failure.
    assert body["pipeline_summary"]["pipeline_state"] != "Failed"

    results = body["validation_run"]["results"]
    # required_column_validator already reports every missing FactSales column.
    assert any(r["validator"] == "required_column" and "DateKey" in r["message"] for r in results)
    # referential_integrity_validator now reports a finding per rule instead
    # of raising -- the exact fix for this incident.
    referential_findings = [r for r in results if r["validator"] == "referential_integrity"]
    assert len(referential_findings) == 9  # one per ESIP Sales referential_integrity_rule
    assert all("source column" in r["message"] and "not present in the dataset" in r["message"] for r in referential_findings)


# -- 11/12. reset clears state, re-run works ---------------------------------

def test_reset_clears_state_and_rerun_works() -> None:
    session_id = _new_session_id()
    _prepare_job(session_id, "ResetRerunProfile")
    client.post("/validation/run", headers=_headers(session_id))

    reset_response = client.post("/validation/reset", headers=_headers(session_id))
    assert reset_response.status_code == 200
    assert reset_response.json()["validation_status"] == "Not run"

    after_reset = client.get("/validation/current", headers=_headers(session_id))
    assert after_reset.status_code == 404

    rerun = client.post("/validation/run", headers=_headers(session_id))
    assert rerun.status_code == 200
    assert rerun.json()["profile_name"] == "ResetRerunProfile"


# -- reset with no active job -------------------------------------------------

def test_reset_with_no_active_job_returns_404() -> None:
    session_id = _new_session_id()

    response = client.post("/validation/reset", headers=_headers(session_id))

    assert response.status_code == 404


# -- 14. two sessions cannot see each other's validation ---------------------

def test_session_isolation_for_validation() -> None:
    session_a = _new_session_id()
    session_b = _new_session_id()
    _prepare_job(session_a, "IsolationProfileA")
    client.post("/validation/run", headers=_headers(session_a))

    response_a = client.get("/validation/current", headers=_headers(session_a))
    response_b = client.get("/validation/current", headers=_headers(session_b))

    assert response_a.status_code == 200
    assert response_b.status_code == 404


# -- filesystem path never appears -------------------------------------------

def test_validation_outcome_never_exposes_filesystem_path() -> None:
    session_id = _new_session_id()
    _prepare_job(session_id, "PathCheckProfile")

    response = client.post("/validation/run", headers=_headers(session_id))

    raw = response.text
    assert "source_path" not in raw
    assert "/tmp" not in raw


# -- 13. history stays synchronized via existing ProcessingService behavior -

def test_history_synchronized_after_run_and_reset() -> None:
    from vista_api.deps import get_session_manager

    session_id = _new_session_id()
    _prepare_job(session_id, "HistorySyncProfile")
    client.post("/validation/run", headers=_headers(session_id))

    record = get_session_manager().get(session_id)
    history = record.metadata_service._session.history  # test-only introspection, not router logic
    assert len(history) == 1
    assert history[0].validation_status == "Completed"

    client.post("/validation/reset", headers=_headers(session_id))
    history_after_reset = record.metadata_service._session.history
    assert history_after_reset[0].validation_status == "Not run"
