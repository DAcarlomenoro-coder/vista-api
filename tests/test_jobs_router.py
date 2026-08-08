"""WEB-007: job endpoints -- thin translation over
services.processing_service.ProcessingService.create_job() and the existing
SessionState active-job read/clear operations. Every check proven here is
performed by Desktop code; this file proves the API surface and session
isolation, not new job-creation logic.
"""

import json

from fastapi.testclient import TestClient

from vista_api.main import app

from tests.conftest import session_headers as _headers

client = TestClient(app)

_SAMPLE_CSV = b"OrderLineID,OrderID,Revenue\n1,100,250.5\n2,100,75.0\n"


def _new_session_id() -> str:
    response = client.get("/jobs/active")
    return response.headers["X-VISTA-Session-Id"]


def _upload_dataset(session_id: str) -> str:
    response = client.post(
        "/datasets/upload", headers=_headers(session_id), files={"file": ("sales.csv", _SAMPLE_CSV, "text/csv")}
    )
    return response.json()["metadata"]["dataset_id"]


def _import_session_profile(session_id: str, name: str) -> None:
    payload = json.dumps({"name": name, "required_columns": ["OrderID"]}).encode("utf-8")
    response = client.post(
        "/profiles/import", headers=_headers(session_id), files={"file": ("p.json", payload, "application/json")}
    )
    assert response.status_code == 200


# -- 7/9. job creation with a built-in profile ------------------------------

def test_job_creation_uses_a_built_in_profile() -> None:
    session_id = _new_session_id()
    dataset_id = _upload_dataset(session_id)

    response = client.post("/jobs", headers=_headers(session_id), json={"dataset_id": dataset_id, "profile_name": "Custom"})

    assert response.status_code == 200
    job = response.json()
    assert job["active"] is True
    assert job["profile_name"] == "Custom"
    assert job["filename"] == "sales.csv"
    assert job["row_count"] == 2


# -- 8/9. job creation with a session-registered profile --------------------

def test_job_creation_uses_a_session_registered_profile() -> None:
    session_id = _new_session_id()
    _import_session_profile(session_id, "JobsSessionProfile")
    dataset_id = _upload_dataset(session_id)

    response = client.post(
        "/jobs", headers=_headers(session_id), json={"dataset_id": dataset_id, "profile_name": "JobsSessionProfile"}
    )

    assert response.status_code == 200
    assert response.json()["profile_name"] == "JobsSessionProfile"


# -- missing dataset ----------------------------------------------------

def test_job_creation_with_missing_dataset_returns_404() -> None:
    session_id = _new_session_id()

    response = client.post("/jobs", headers=_headers(session_id), json={"dataset_id": "does-not-exist", "profile_name": "Custom"})

    assert response.status_code == 404


# -- missing profile ------------------------------------------------------

def test_job_creation_with_missing_profile_returns_404() -> None:
    session_id = _new_session_id()
    dataset_id = _upload_dataset(session_id)

    response = client.post("/jobs", headers=_headers(session_id), json={"dataset_id": dataset_id, "profile_name": "NoSuchProfile"})

    assert response.status_code == 404


# -- 10. active job belongs to current session ------------------------------

def test_active_job_belongs_to_current_session() -> None:
    session_id = _new_session_id()
    dataset_id = _upload_dataset(session_id)
    client.post("/jobs", headers=_headers(session_id), json={"dataset_id": dataset_id, "profile_name": "Custom"})

    response = client.get("/jobs/active", headers=_headers(session_id))

    assert response.status_code == 200
    body = response.json()
    assert body["active"] is True
    assert body["filename"] == "sales.csv"


# -- 11. session isolation for active jobs -----------------------------------

def test_session_isolation_for_active_jobs() -> None:
    session_a = _new_session_id()
    session_b = _new_session_id()
    dataset_id = _upload_dataset(session_a)
    client.post("/jobs", headers=_headers(session_a), json={"dataset_id": dataset_id, "profile_name": "Custom"})

    response_a = client.get("/jobs/active", headers=_headers(session_a))
    response_b = client.get("/jobs/active", headers=_headers(session_b))

    assert response_a.json()["active"] is True
    assert response_b.json()["active"] is False
    assert response_b.json()["filename"] is None


# -- filesystem path never appears in the active-job response ---------------

def test_active_job_response_never_exposes_filesystem_path() -> None:
    session_id = _new_session_id()
    dataset_id = _upload_dataset(session_id)
    client.post("/jobs", headers=_headers(session_id), json={"dataset_id": dataset_id, "profile_name": "Custom"})

    response = client.get("/jobs/active", headers=_headers(session_id))

    raw = response.text
    assert "source_path" not in raw
    assert "/tmp" not in raw


# -- DELETE /jobs/active clears the active job -------------------------------

def test_clear_active_job() -> None:
    session_id = _new_session_id()
    dataset_id = _upload_dataset(session_id)
    client.post("/jobs", headers=_headers(session_id), json={"dataset_id": dataset_id, "profile_name": "Custom"})

    response = client.delete("/jobs/active", headers=_headers(session_id))

    assert response.status_code == 200
    assert response.json()["active"] is False

    confirm = client.get("/jobs/active", headers=_headers(session_id))
    assert confirm.json()["active"] is False
