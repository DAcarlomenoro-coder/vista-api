"""WEB-009: dashboard endpoint -- pure aggregation/read over existing
SessionState.history/get_active_workspace()/pipeline summaries. Every value
proven here already exists on Desktop domain objects; this file proves the
API surface, aggregation correctness, and session isolation.
"""

import json
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from vista_api.adapters.dashboard import _build_overview
from vista_api.main import app

from tests.conftest import session_headers as _headers
from models.job_summary import JobSummary

client = TestClient(app)

_CLEAN_CSV = b"OrderID,Amount\n1,10\n2,20\n3,30\n"
_BAD_CSV = b"OrderID,Amount\n1,10\n1,20\n,30\n"


def _new_session_id() -> str:
    response = client.get("/dashboard")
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


def _run_job(session_id: str, profile_name: str, csv_bytes: bytes) -> dict:
    _import_profile(session_id, profile_name)
    dataset_id = client.post(
        "/datasets/upload", headers=_headers(session_id), files={"file": ("orders.csv", csv_bytes, "text/csv")}
    ).json()["metadata"]["dataset_id"]
    client.post("/jobs", headers=_headers(session_id), json={"dataset_id": dataset_id, "profile_name": profile_name})
    return client.post("/validation/run", headers=_headers(session_id)).json()


# -- 1. empty-session dashboard works ----------------------------------------

def test_empty_session_dashboard_returns_valid_response_with_null_sections() -> None:
    session_id = _new_session_id()

    response = client.get("/dashboard", headers=_headers(session_id))

    assert response.status_code == 200
    body = response.json()
    assert body["session_overview"] == {
        "total_jobs": 0, "approved": 0, "review_required": 0, "rejected": 0, "average_quality_score": None,
    }
    assert body["active_dataset"] is None
    assert body["governance"] is None
    assert body["validation_coverage"] is None
    assert body["pipeline_summary"] is None
    assert body["recent_jobs"] == []


# -- 2/3/6/8/9. one validated (clean) job populates all active sections -----

def test_one_validated_clean_job_populates_all_active_sections() -> None:
    session_id = _new_session_id()
    _run_job(session_id, "DashCleanProfile", _CLEAN_CSV)

    response = client.get("/dashboard", headers=_headers(session_id))

    assert response.status_code == 200
    body = response.json()
    assert body["session_overview"]["total_jobs"] == 1
    assert body["session_overview"]["approved"] == 1
    assert body["session_overview"]["review_required"] == 0
    assert body["session_overview"]["rejected"] == 0
    assert body["session_overview"]["average_quality_score"] == 100.0

    assert body["active_dataset"]["filename"] == "orders.csv"
    assert body["active_dataset"]["profile_name"] == "DashCleanProfile"

    assert body["governance"]["decision"] == "Approved"
    assert body["governance"]["etl_ready"] is True

    coverage = body["validation_coverage"]
    assert coverage["errors"] == 0
    assert coverage["validators_executed"] > 0
    assert coverage["passed"] == coverage["validators_executed"]

    assert body["pipeline_summary"]["pipeline_state"] != "Failed"
    assert len(body["pipeline_summary"]["stage_summaries"]) == 2


# -- 5. rejected count correct + 7. recent jobs ordering + 10. synchronized history --

def test_rejected_job_updates_counts_and_recent_jobs_order() -> None:
    session_id = _new_session_id()
    _run_job(session_id, "DashCleanProfile", _CLEAN_CSV)
    _run_job(session_id, "DashBadProfile", _BAD_CSV)

    response = client.get("/dashboard", headers=_headers(session_id))
    body = response.json()

    assert body["session_overview"]["total_jobs"] == 2
    assert body["session_overview"]["approved"] == 1
    assert body["session_overview"]["rejected"] == 1
    assert 0 < body["session_overview"]["average_quality_score"] < 100

    recent = body["recent_jobs"]
    assert len(recent) == 2
    assert recent[0]["profile"] == "DashBadProfile"  # most recent first
    assert recent[1]["profile"] == "DashCleanProfile"

    assert body["governance"]["decision"] == "Rejected"
    assert body["validation_coverage"]["errors"] > 0


# -- 4/6. review-required bucket + average -- unit-level (real validators
# don't reliably produce a warning-only outcome from a 2-column test fixture,
# so the aggregation itself is proven directly against synthetic JobSummary
# records instead of coaxing a specific governance branch through the API).

def test_overview_aggregation_buckets_and_averages_all_three_decision_types() -> None:
    now = datetime.now(timezone.utc)

    def summary(effective_decision, quality_score):
        return JobSummary(
            job_id="j", filename="f.csv", profile="p", created_at=now, row_count=1, column_count=1,
            validation_status="Completed", quality_score=quality_score, quality_band="Good",
            automated_decision=effective_decision, effective_decision=effective_decision, etl_ready=False, stale=False,
        )

    history = [
        summary("Approved", 100.0),
        summary("Review required", 80.0),
        summary("Rejected", 40.0),
        summary(None, None),  # prepared but never validated -- must not skew any bucket or the average
    ]

    overview = _build_overview(history)

    assert overview.total_jobs == 4
    assert overview.approved == 1
    assert overview.review_required == 1
    assert overview.rejected == 1
    assert overview.average_quality_score == (100.0 + 80.0 + 40.0) / 3


# -- 11. session isolation ----------------------------------------------------

def test_session_isolation_for_dashboard() -> None:
    session_a = _new_session_id()
    session_b = _new_session_id()
    _run_job(session_a, "DashIsolationProfile", _CLEAN_CSV)

    response_a = client.get("/dashboard", headers=_headers(session_a))
    response_b = client.get("/dashboard", headers=_headers(session_b))

    assert response_a.json()["session_overview"]["total_jobs"] == 1
    assert response_b.json()["session_overview"]["total_jobs"] == 0
    assert response_b.json()["active_dataset"] is None


# -- filesystem path never appears -------------------------------------------

def test_dashboard_never_exposes_filesystem_path() -> None:
    session_id = _new_session_id()
    _run_job(session_id, "DashPathCheckProfile", _CLEAN_CSV)

    response = client.get("/dashboard", headers=_headers(session_id))

    raw = response.text
    assert "source_path" not in raw
    assert "/tmp" not in raw
