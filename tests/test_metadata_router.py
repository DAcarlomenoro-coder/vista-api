"""WEB-003: metadata endpoints -- thin translation over the existing Desktop
metadata domain packages. Every check proven here is performed by Desktop
code (MetadataLoader, SchemaDraft, ProcessingService); this file proves the
API surface, not new validation logic.
"""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from vista_api.main import app

from tests.conftest import session_headers as _headers

client = TestClient(app)

_PROJECT_ROOT = Path(__file__).resolve().parents[2] / "enterprise-sales-intelligence-platform-esip-you"


def _new_session_id() -> str:
    """A request with no session header gets a freshly created session --
    capture the id the server assigns so later calls in the same test can
    reuse it."""
    response = client.get("/metadata/schemas")
    return response.headers["X-VISTA-Session-Id"]


def _full_schema_payload(name: str = "Imported Schema") -> bytes:
    return json.dumps({
        "name": name,
        "version": "1.0",
        "columns": [
            {"name": "OrderID", "data_type": "number", "required": True, "nullable": False},
            {"name": "Amount", "data_type": "number", "required": True, "nullable": True},
        ],
        "key_columns": ["OrderID"],
        "expected_headers": ["OrderID", "Amount"],
    }).encode("utf-8")


# -- 1. built-in schemas list and load correctly ---------------------------

def test_built_in_schemas_list_and_load_correctly() -> None:
    session_id = _new_session_id()

    listed = client.get("/metadata/schemas", headers=_headers(session_id)).json()["schemas"]
    assert "FactSales" in listed

    loaded = client.get("/metadata/schemas/FactSales", headers=_headers(session_id)).json()
    assert loaded["name"] == "FactSales"
    assert len(loaded["columns"]) > 0


# -- 2. blank draft creation ------------------------------------------------

def test_blank_draft_creation() -> None:
    session_id = _new_session_id()

    response = client.post("/metadata/drafts", headers=_headers(session_id))

    assert response.status_code == 200
    draft = response.json()
    assert draft["name"] == ""
    assert draft["columns"] == []
    assert draft["is_dirty"] is False


# -- 3. seed draft from built-in schema -------------------------------------

def test_seed_draft_from_built_in_schema() -> None:
    session_id = _new_session_id()

    response = client.post("/metadata/drafts/from-schema/FactSales", headers=_headers(session_id))

    assert response.status_code == 200
    draft = response.json()
    assert draft["name"] == "FactSales"
    assert len(draft["columns"]) > 0
    assert draft["is_dirty"] is False


# -- 4. schema-level draft edits --------------------------------------------

def test_schema_level_draft_edits() -> None:
    session_id = _new_session_id()
    draft_id = client.post("/metadata/drafts", headers=_headers(session_id)).json()["draft_id"]

    response = client.patch(
        f"/metadata/drafts/{draft_id}",
        headers=_headers(session_id),
        json={"name": "WebSchema", "version": "2.0", "description": "test", "key_columns": ["A"], "expected_headers": ["A", "B"]},
    )

    assert response.status_code == 200
    draft = response.json()
    assert draft["name"] == "WebSchema"
    assert draft["version"] == "2.0"
    assert draft["description"] == "test"
    assert draft["key_columns"] == ["A"]
    assert draft["expected_headers"] == ["A", "B"]
    assert draft["is_dirty"] is True


# -- 5. add/edit/remove columns ---------------------------------------------

def test_add_edit_remove_columns() -> None:
    session_id = _new_session_id()
    draft_id = client.post("/metadata/drafts", headers=_headers(session_id)).json()["draft_id"]
    column = {"name": "A", "data_type": "string", "required": True, "nullable": True, "role": "unclassified", "aliases": []}

    added = client.post(f"/metadata/drafts/{draft_id}/columns", headers=_headers(session_id), json=column)
    assert added.status_code == 200
    assert [c["name"] for c in added.json()["columns"]] == ["A"]

    updated = client.put(
        f"/metadata/drafts/{draft_id}/columns/A", headers=_headers(session_id),
        json={**column, "name": "A", "data_type": "number", "role": "measure"},
    )
    assert updated.status_code == 200
    assert updated.json()["columns"][0]["data_type"] == "number"
    assert updated.json()["columns"][0]["role"] == "measure"

    removed = client.delete(f"/metadata/drafts/{draft_id}/columns/A", headers=_headers(session_id))
    assert removed.status_code == 200
    assert removed.json()["columns"] == []


# -- 6. duplicate column rejection uses existing domain behavior -----------

def test_duplicate_column_rejection_uses_existing_domain_behavior() -> None:
    session_id = _new_session_id()
    draft_id = client.post("/metadata/drafts", headers=_headers(session_id)).json()["draft_id"]
    column = {"name": "A", "data_type": "string"}
    client.post(f"/metadata/drafts/{draft_id}/columns", headers=_headers(session_id), json=column)

    response = client.post(f"/metadata/drafts/{draft_id}/columns", headers=_headers(session_id), json=column)

    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]


# -- 7. column removal cleans key_columns/expected_headers ------------------

def test_column_removal_cleans_key_columns_and_expected_headers() -> None:
    session_id = _new_session_id()
    draft_id = client.post("/metadata/drafts", headers=_headers(session_id)).json()["draft_id"]
    client.post(f"/metadata/drafts/{draft_id}/columns", headers=_headers(session_id), json={"name": "A", "data_type": "string"})
    client.patch(f"/metadata/drafts/{draft_id}", headers=_headers(session_id), json={"key_columns": ["A"], "expected_headers": ["A"]})

    response = client.delete(f"/metadata/drafts/{draft_id}/columns/A", headers=_headers(session_id))

    draft = response.json()
    assert draft["key_columns"] == []
    assert draft["expected_headers"] == []


# -- 8. valid JSON import ----------------------------------------------------

def test_valid_json_import() -> None:
    session_id = _new_session_id()

    response = client.post(
        "/metadata/import", headers=_headers(session_id),
        files={"file": ("schema.json", _full_schema_payload("Imported Schema One"), "application/json")},
    )

    assert response.status_code == 200
    schema = response.json()
    assert schema["name"] == "Imported Schema One"
    assert len(schema["columns"]) == 2


# -- 9. >1 MB import rejected before parsing --------------------------------

def test_oversized_import_rejected_before_parsing() -> None:
    session_id = _new_session_id()
    oversized = b"x" * (1024 * 1024 + 1)  # not valid JSON, on purpose -- proves rejection precedes parsing

    response = client.post(
        "/metadata/import", headers=_headers(session_id),
        files={"file": ("oversized.json", oversized, "application/json")},
    )

    assert response.status_code == 413


# -- 10. >500 columns rejected ------------------------------------------------

def test_too_many_columns_rejected() -> None:
    session_id = _new_session_id()
    payload = json.dumps({
        "name": "TooManyColumns",
        "columns": [{"name": f"col_{i}", "data_type": "string"} for i in range(501)],
    }).encode("utf-8")

    response = client.post(
        "/metadata/import", headers=_headers(session_id),
        files={"file": ("wide.json", payload, "application/json")},
    )

    assert response.status_code == 422
    assert "500 columns" in response.json()["detail"]


# -- 11. malformed metadata rejected -----------------------------------------

def test_malformed_metadata_rejected() -> None:
    session_id = _new_session_id()

    response = client.post(
        "/metadata/import", headers=_headers(session_id),
        files={"file": ("broken.json", b"{not valid json", "application/json")},
    )

    assert response.status_code == 400


# -- 12. built-in-name collision rejected ------------------------------------

def test_built_in_name_collision_rejected() -> None:
    session_id = _new_session_id()

    response = client.post(
        "/metadata/import", headers=_headers(session_id),
        files={"file": ("factsales.json", _full_schema_payload("FactSales"), "application/json")},
    )

    assert response.status_code == 409
    assert "built-in" in response.json()["detail"]


# -- 13. same-name session import replaces prior session schema -------------

def test_same_name_session_import_replaces_prior_session_schema() -> None:
    session_id = _new_session_id()
    client.post(
        "/metadata/import", headers=_headers(session_id),
        files={"file": ("v1.json", _full_schema_payload("Replaceable"), "application/json")},
    )

    updated_payload = json.dumps({
        "name": "Replaceable", "columns": [{"name": "OnlyColumn", "data_type": "string"}],
    }).encode("utf-8")
    response = client.post(
        "/metadata/import", headers=_headers(session_id),
        files={"file": ("v2.json", updated_payload, "application/json")},
    )

    assert response.status_code == 200
    schema = response.json()
    assert [c["name"] for c in schema["columns"]] == ["OnlyColumn"]

    fetched = client.get("/metadata/schemas/Replaceable", headers=_headers(session_id)).json()
    assert [c["name"] for c in fetched["columns"]] == ["OnlyColumn"]


# -- 14. register draft creates session schema -------------------------------

def test_register_draft_creates_session_schema() -> None:
    session_id = _new_session_id()
    draft_id = client.post("/metadata/drafts", headers=_headers(session_id)).json()["draft_id"]
    client.patch(f"/metadata/drafts/{draft_id}", headers=_headers(session_id), json={"name": "RegisteredSchema"})
    client.post(f"/metadata/drafts/{draft_id}/columns", headers=_headers(session_id), json={"name": "A", "data_type": "string"})

    response = client.post(f"/metadata/drafts/{draft_id}/register", headers=_headers(session_id))

    assert response.status_code == 200
    assert response.json()["name"] == "RegisteredSchema"
    listed = client.get("/metadata/schemas", headers=_headers(session_id)).json()["schemas"]
    assert "RegisteredSchema" in listed


# -- 15. export round-trips through existing MetadataLoader -----------------

def test_export_round_trips_through_existing_metadata_loader(tmp_path: Path) -> None:
    import sys

    sys.path.insert(0, str(_PROJECT_ROOT))
    from metadata.metadata_loader import MetadataLoader

    session_id = _new_session_id()
    draft_id = client.post("/metadata/drafts", headers=_headers(session_id)).json()["draft_id"]
    client.patch(f"/metadata/drafts/{draft_id}", headers=_headers(session_id), json={"name": "ExportedSchema"})
    client.post(f"/metadata/drafts/{draft_id}/columns", headers=_headers(session_id), json={"name": "A", "data_type": "string"})

    response = client.get(f"/metadata/drafts/{draft_id}/export", headers=_headers(session_id))
    assert response.status_code == 200

    export_path = tmp_path / "exported.json"
    export_path.write_bytes(response.content)
    reloaded = MetadataLoader.load_definition(export_path)

    assert reloaded.name == "ExportedSchema"
    assert reloaded.columns[0].name == "A"


# -- 16. two sessions cannot see each other's drafts -------------------------

def test_two_sessions_cannot_see_each_others_drafts() -> None:
    session_a = _new_session_id()
    session_b = _new_session_id()
    draft_id = client.post("/metadata/drafts", headers=_headers(session_a)).json()["draft_id"]

    response = client.get(f"/metadata/drafts/{draft_id}", headers=_headers(session_b))

    assert response.status_code == 404


# -- 17. two sessions cannot see each other's registered schemas ------------

def test_two_sessions_cannot_see_each_others_registered_schemas() -> None:
    session_a = _new_session_id()
    session_b = _new_session_id()
    draft_id = client.post("/metadata/drafts", headers=_headers(session_a)).json()["draft_id"]
    client.patch(f"/metadata/drafts/{draft_id}", headers=_headers(session_a), json={"name": "OnlyInSessionA"})
    client.post(f"/metadata/drafts/{draft_id}/columns", headers=_headers(session_a), json={"name": "A", "data_type": "string"})
    client.post(f"/metadata/drafts/{draft_id}/register", headers=_headers(session_a))

    listed_b = client.get("/metadata/schemas", headers=_headers(session_b)).json()["schemas"]
    assert "OnlyInSessionA" not in listed_b

    fetched_b = client.get("/metadata/schemas/OnlyInSessionA", headers=_headers(session_b))
    assert fetched_b.status_code == 404

    listed_a = client.get("/metadata/schemas", headers=_headers(session_a)).json()["schemas"]
    assert "OnlyInSessionA" in listed_a


# -- 18. built-in Desktop metadata definitions remain unchanged -------------

def test_built_in_metadata_definitions_remain_unchanged() -> None:
    definitions_dir = _PROJECT_ROOT / "metadata" / "definitions"
    before = {path.name: path.read_bytes() for path in definitions_dir.glob("*.json")}

    session_id = _new_session_id()
    client.post(
        "/metadata/import", headers=_headers(session_id),
        files={"file": ("schema.json", _full_schema_payload("Untouched Check"), "application/json")},
    )
    draft_id = client.post("/metadata/drafts/from-schema/FactSales", headers=_headers(session_id)).json()["draft_id"]
    client.post(f"/metadata/drafts/{draft_id}/columns", headers=_headers(session_id), json={"name": "NewCol", "data_type": "string"})
    client.post(f"/metadata/drafts/{draft_id}/register", headers=_headers(session_id))

    after = {path.name: path.read_bytes() for path in definitions_dir.glob("*.json")}
    assert before == after
