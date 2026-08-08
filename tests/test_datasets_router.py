"""WEB-007: dataset upload endpoints -- thin translation over the existing
Desktop ingestion domain (DatasetFileLoader, inspect_file, get_supported_extension).
Every check proven here is performed by Desktop code; this file proves the
API surface (bounds, extension rejection, session isolation, no filesystem
path leakage), not new parsing logic.
"""

from fastapi.testclient import TestClient

from vista_api.main import app

from tests.conftest import session_headers as _headers

client = TestClient(app)

_SAMPLE_CSV = b"OrderLineID,OrderID,Revenue\n1,100,250.5\n2,100,75.0\n3,101,300.0\n"


def _new_session_id() -> str:
    response = client.get("/datasets", headers=_headers(None))
    return response.headers["X-VISTA-Session-Id"]


def _upload(session_id: str, filename: str = "sales.csv", content: bytes = _SAMPLE_CSV, content_type: str = "text/csv"):
    return client.post(
        "/datasets/upload", headers=_headers(session_id), files={"file": (filename, content, content_type)}
    )


# -- 1. CSV upload succeeds -------------------------------------------------

def test_csv_upload_succeeds() -> None:
    session_id = _new_session_id()

    response = _upload(session_id)

    assert response.status_code == 200
    body = response.json()
    assert body["metadata"]["filename"] == "sales.csv"
    assert body["metadata"]["row_count"] == 3
    assert body["metadata"]["column_count"] == 3
    assert body["metadata"]["column_names"] == ["OrderLineID", "OrderID", "Revenue"]
    assert body["preview"][0]["OrderID"] == 100


# -- 2. unsupported extension rejected --------------------------------------

def test_unsupported_extension_rejected() -> None:
    session_id = _new_session_id()

    response = _upload(session_id, filename="sales.txt", content=b"a,b\n1,2\n", content_type="text/plain")

    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


# -- 3. oversized upload rejected before parsing ----------------------------

def test_oversized_upload_rejected_before_parsing() -> None:
    session_id = _new_session_id()
    oversized = b"OrderLineID,OrderID\n" + b"1,2\n" * (11 * 1024 * 1024 // 4)  # > 10 MB configured limit

    response = _upload(session_id, filename="huge.csv", content=oversized)

    assert response.status_code == 413
    assert "exceeds the maximum upload size" in response.json()["detail"]


# -- 4. dataset metadata returned correctly ---------------------------------

def test_dataset_metadata_returned_correctly() -> None:
    session_id = _new_session_id()
    upload_body = _upload(session_id).json()
    dataset_id = upload_body["metadata"]["dataset_id"]

    listed = client.get("/datasets", headers=_headers(session_id)).json()["datasets"]
    assert any(entry["dataset_id"] == dataset_id for entry in listed)

    fetched = client.get(f"/datasets/{dataset_id}", headers=_headers(session_id)).json()
    assert fetched["row_count"] == 3
    assert fetched["extension"] == ".csv"


# -- 5. filesystem path never appears in response ---------------------------

def test_filesystem_path_never_appears_in_response() -> None:
    session_id = _new_session_id()

    response = _upload(session_id)

    raw = response.text
    assert "source_path" not in raw
    assert "/tmp" not in raw
    assert "Users" not in raw


# -- 6. two sessions cannot see each other's uploads ------------------------

def test_two_sessions_cannot_see_each_others_uploads() -> None:
    session_a = _new_session_id()
    session_b = _new_session_id()
    upload_body = _upload(session_a).json()
    dataset_id = upload_body["metadata"]["dataset_id"]

    response = client.get(f"/datasets/{dataset_id}", headers=_headers(session_b))
    assert response.status_code == 404

    listed_b = client.get("/datasets", headers=_headers(session_b)).json()["datasets"]
    assert all(entry["dataset_id"] != dataset_id for entry in listed_b)

    listed_a = client.get("/datasets", headers=_headers(session_a)).json()["datasets"]
    assert any(entry["dataset_id"] == dataset_id for entry in listed_a)


# -- unexpected finding while proving #2: reject before reading content ----

def test_missing_filename_rejected() -> None:
    session_id = _new_session_id()

    response = _upload(session_id, filename="", content=b"a,b\n1,2\n")

    # FastAPI's own multipart validation rejects a part with no filename
    # (422) before this router's extension check ever runs (400) -- either
    # is a correct "rejected", so both are accepted here.
    assert response.status_code in (400, 422)
