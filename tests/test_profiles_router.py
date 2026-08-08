"""WEB-004: profile endpoints -- thin translation over the existing Desktop
profile domain packages. Every check proven here is performed by Desktop
code (ProfileDraft, ProfileLoader, ProcessingService); this file proves the
API surface, not new validation logic. No test here accesses a private
ProcessingService attribute.
"""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from vista_api.main import app

from tests.conftest import session_headers as _headers

client = TestClient(app)

_PROJECT_ROOT = Path(__file__).resolve().parents[2] / "enterprise-sales-intelligence-platform-esip-you"


def _new_session_id() -> str:
    response = client.get("/profiles")
    return response.headers["X-VISTA-Session-Id"]


def _full_profile_payload(name: str = "Imported Profile") -> bytes:
    return json.dumps({
        "name": name,
        "required_columns": ["OrderID"],
        "expected_data_types": {"OrderID": "number"},
        "business_rules": [{"id": "r1", "column": "OrderID", "operator": "greater_than", "value": 0}],
        "cross_column_rules": [{"id": "cc1", "result_column": "OrderID", "operation": "add", "operands": ["OrderID", "OrderID"], "tolerance": 0.01}],
        "referential_integrity_rules": [{"id": "ri1", "source_column": "OrderID", "reference_dataset": "Dim", "reference_column": "Key"}],
        "etl_mappings": {"target": "warehouse.fact"},
        "warehouse_mappings": {"table": "Fact"},
        "powerbi_model_configuration": {"measure": "Sum"},
        "expected_headers": ["OrderID"],
        "duplicate_columns": ["OrderID"],
        "missing_value_columns": ["OrderID"],
        "metadata_schema_name": "FactSales",
    }).encode("utf-8")


# -- 1. built-in profiles list/load -----------------------------------------

def test_built_in_profiles_list_and_load() -> None:
    session_id = _new_session_id()

    listed = client.get("/profiles", headers=_headers(session_id)).json()["profiles"]
    assert "ESIP Sales" in listed

    loaded = client.get("/profiles/ESIP Sales", headers=_headers(session_id)).json()
    assert loaded["name"] == "ESIP Sales"
    assert len(loaded["business_rules"]) > 0  # ESIP Sales has real business rules


# -- 2. blank profile draft --------------------------------------------------

def test_blank_profile_draft() -> None:
    session_id = _new_session_id()

    response = client.post("/profiles/drafts", headers=_headers(session_id))

    assert response.status_code == 200
    draft = response.json()
    assert draft["name"] == ""
    assert draft["required_columns"] == []
    assert draft["is_dirty"] is False


# -- 3. seed from existing profile ------------------------------------------

def test_seed_draft_from_existing_profile() -> None:
    session_id = _new_session_id()

    response = client.post("/profiles/drafts/from-profile/ESIP Sales", headers=_headers(session_id))

    assert response.status_code == 200
    draft = response.json()
    assert draft["name"] == "ESIP Sales"
    assert len(draft["required_columns"]) > 0
    assert len(draft["business_rules"]) > 0
    assert draft["is_dirty"] is False


# -- 4/5/6. seed from metadata draft, provenance, structural fields ---------

def test_seed_draft_from_metadata_draft_preserves_provenance_and_structure() -> None:
    session_id = _new_session_id()
    metadata_draft_id = client.post("/metadata/drafts", headers=_headers(session_id)).json()["draft_id"]
    client.patch(f"/metadata/drafts/{metadata_draft_id}", headers=_headers(session_id), json={"name": "WebGeneratedSchema", "key_columns": ["OrderID"], "expected_headers": ["OrderID", "Amount"]})
    client.post(f"/metadata/drafts/{metadata_draft_id}/columns", headers=_headers(session_id), json={"name": "OrderID", "data_type": "number", "required": True, "nullable": False})
    client.post(f"/metadata/drafts/{metadata_draft_id}/columns", headers=_headers(session_id), json={"name": "Amount", "data_type": "number", "required": False, "nullable": True})

    response = client.post(f"/profiles/drafts/from-metadata/{metadata_draft_id}", headers=_headers(session_id))

    assert response.status_code == 200
    draft = response.json()
    assert draft["name"] == "WebGeneratedSchema"
    assert draft["generated_from_schema"] == "WebGeneratedSchema"  # provenance preserved
    assert draft["required_columns"] == ["OrderID"]
    assert draft["missing_value_columns"] == ["OrderID"]
    assert draft["duplicate_columns"] == ["OrderID"]
    assert draft["expected_headers"] == ["OrderID", "Amount"]
    assert draft["expected_data_types"] == {"OrderID": "number", "Amount": "number"}
    assert draft["business_rules"] == []  # never invented
    assert draft["is_dirty"] is False

    # the generated profile is also registered in the session, per Desktop's own flow
    listed = client.get("/profiles", headers=_headers(session_id)).json()["profiles"]
    assert "WebGeneratedSchema" in listed


# -- 7. structural draft edits -----------------------------------------------

def test_structural_draft_edits() -> None:
    session_id = _new_session_id()
    draft_id = client.post("/profiles/drafts", headers=_headers(session_id)).json()["draft_id"]

    response = client.patch(
        f"/profiles/drafts/{draft_id}", headers=_headers(session_id),
        json={
            "name": "EditedProfile", "required_columns": ["A", "B"], "expected_headers": ["A", "B"],
            "duplicate_columns": ["A"], "missing_value_columns": ["B"], "expected_data_types": {},
        },
    )

    assert response.status_code == 200
    draft = response.json()
    assert draft["name"] == "EditedProfile"
    assert sorted(draft["required_columns"]) == ["A", "B"]
    assert sorted(draft["expected_headers"]) == ["A", "B"]
    assert draft["duplicate_columns"] == ["A"]
    assert draft["missing_value_columns"] == ["B"]
    assert draft["is_dirty"] is True


# -- 8. preserved fields survive edits ---------------------------------------

def test_preserved_fields_survive_structural_edits() -> None:
    session_id = _new_session_id()
    import_response = client.post(
        "/profiles/import", headers=_headers(session_id),
        files={"file": ("p.json", _full_profile_payload("PreservedFieldsCheck"), "application/json")},
    )
    draft_id = client.post("/profiles/drafts/from-profile/PreservedFieldsCheck", headers=_headers(session_id)).json()["draft_id"]

    response = client.patch(f"/profiles/drafts/{draft_id}", headers=_headers(session_id), json={"required_columns": []})

    draft = response.json()
    imported = import_response.json()
    assert draft["business_rules"] == imported["business_rules"]
    assert draft["cross_column_rules"] == imported["cross_column_rules"]
    assert draft["referential_integrity_rules"] == imported["referential_integrity_rules"]
    assert draft["etl_mappings"] == imported["etl_mappings"]
    assert draft["warehouse_mappings"] == imported["warehouse_mappings"]
    assert draft["powerbi_model_configuration"] == imported["powerbi_model_configuration"]
    assert draft["generated_from_schema"] == "FactSales"


# -- 9. restore works ---------------------------------------------------------

def test_restore_resets_structural_edits() -> None:
    session_id = _new_session_id()
    draft_id = client.post("/profiles/drafts/from-profile/ESIP Sales", headers=_headers(session_id)).json()["draft_id"]
    original_required = client.get(f"/profiles/drafts/{draft_id}", headers=_headers(session_id)).json()["required_columns"]
    client.patch(f"/profiles/drafts/{draft_id}", headers=_headers(session_id), json={"required_columns": []})

    response = client.post(f"/profiles/drafts/{draft_id}/restore", headers=_headers(session_id))

    assert response.status_code == 200
    draft = response.json()
    assert sorted(draft["required_columns"]) == sorted(original_required)
    assert draft["is_dirty"] is False


# -- 10. valid profile import -------------------------------------------------

def test_valid_profile_import() -> None:
    session_id = _new_session_id()

    response = client.post(
        "/profiles/import", headers=_headers(session_id),
        files={"file": ("p.json", _full_profile_payload("ValidImport"), "application/json")},
    )

    assert response.status_code == 200
    profile = response.json()
    assert profile["name"] == "ValidImport"
    assert profile["required_columns"] == ["OrderID"]
    assert profile["metadata_schema_name"] == "FactSales"


# -- 11. >1 MB import rejected before parsing --------------------------------

def test_oversized_profile_import_rejected_before_parsing() -> None:
    session_id = _new_session_id()
    oversized = b"x" * (1024 * 1024 + 1)  # not valid JSON, on purpose

    response = client.post(
        "/profiles/import", headers=_headers(session_id),
        files={"file": ("oversized.json", oversized, "application/json")},
    )

    assert response.status_code == 413


# -- 12. malformed profile rejected ------------------------------------------

def test_malformed_profile_rejected() -> None:
    session_id = _new_session_id()

    response = client.post(
        "/profiles/import", headers=_headers(session_id),
        files={"file": ("broken.json", b"{not valid json", "application/json")},
    )

    assert response.status_code == 400


# -- 13. built-in collision rejected -----------------------------------------

def test_built_in_collision_rejected() -> None:
    session_id = _new_session_id()

    response = client.post(
        "/profiles/import", headers=_headers(session_id),
        files={"file": ("esip.json", _full_profile_payload("ESIP Sales"), "application/json")},
    )

    assert response.status_code == 409
    assert "built-in" in response.json()["detail"]


# -- 14. same-name session profile replacement -------------------------------

def test_same_name_session_profile_replacement() -> None:
    session_id = _new_session_id()
    client.post("/profiles/import", headers=_headers(session_id), files={"file": ("v1.json", _full_profile_payload("Replaceable"), "application/json")})

    updated = json.dumps({"name": "Replaceable", "required_columns": ["OnlyThis"]}).encode("utf-8")
    response = client.post("/profiles/import", headers=_headers(session_id), files={"file": ("v2.json", updated, "application/json")})

    assert response.status_code == 200
    assert response.json()["required_columns"] == ["OnlyThis"]
    fetched = client.get("/profiles/Replaceable", headers=_headers(session_id)).json()
    assert fetched["required_columns"] == ["OnlyThis"]


# -- 15. register draft -------------------------------------------------------

def test_register_draft_creates_session_profile() -> None:
    session_id = _new_session_id()
    draft_id = client.post("/profiles/drafts", headers=_headers(session_id)).json()["draft_id"]
    client.patch(f"/profiles/drafts/{draft_id}", headers=_headers(session_id), json={"name": "RegisteredProfile", "required_columns": ["A"]})

    response = client.post(f"/profiles/drafts/{draft_id}/register", headers=_headers(session_id))

    assert response.status_code == 200
    assert response.json()["name"] == "RegisteredProfile"
    listed = client.get("/profiles", headers=_headers(session_id)).json()["profiles"]
    assert "RegisteredProfile" in listed


# -- 16. export round-trips through ProfileLoader ----------------------------

def test_export_round_trips_through_profile_loader(tmp_path: Path) -> None:
    import sys

    sys.path.insert(0, str(_PROJECT_ROOT))
    from profiles.profile_loader import ProfileLoader

    session_id = _new_session_id()
    client.post("/profiles/import", headers=_headers(session_id), files={"file": ("p.json", _full_profile_payload("ExportRoundTrip"), "application/json")})

    response = client.get("/profiles/ExportRoundTrip/export", headers=_headers(session_id))
    assert response.status_code == 200

    export_path = tmp_path / "exported.json"
    export_path.write_bytes(response.content)
    reloaded = ProfileLoader.load_definition(export_path)

    assert reloaded.name == "ExportRoundTrip"
    assert reloaded.required_columns == ("OrderID",)
    assert reloaded.business_rules == ({"id": "r1", "column": "OrderID", "operator": "greater_than", "value": 0},)
    assert reloaded.metadata_schema_name == "FactSales"


# -- 17. two sessions cannot see each other's profile drafts -----------------

def test_two_sessions_cannot_see_each_others_profile_drafts() -> None:
    session_a = _new_session_id()
    session_b = _new_session_id()
    draft_id = client.post("/profiles/drafts", headers=_headers(session_a)).json()["draft_id"]

    response = client.get(f"/profiles/drafts/{draft_id}", headers=_headers(session_b))

    assert response.status_code == 404


# -- 18. two sessions cannot see each other's session profiles --------------

def test_two_sessions_cannot_see_each_others_session_profiles() -> None:
    session_a = _new_session_id()
    session_b = _new_session_id()
    client.post("/profiles/import", headers=_headers(session_a), files={"file": ("p.json", _full_profile_payload("OnlyInSessionA"), "application/json")})

    listed_b = client.get("/profiles", headers=_headers(session_b)).json()["profiles"]
    assert "OnlyInSessionA" not in listed_b
    fetched_b = client.get("/profiles/OnlyInSessionA", headers=_headers(session_b))
    assert fetched_b.status_code == 404

    listed_a = client.get("/profiles", headers=_headers(session_a)).json()["profiles"]
    assert "OnlyInSessionA" in listed_a


# -- 19. no private ProcessingService attribute access -----------------------

def test_no_private_processing_service_attribute_access_in_profiles_files() -> None:
    for relative in ("vista_api/routers/profiles.py", "vista_api/adapters/profiles.py"):
        source = (_PROJECT_ROOT.parent / "vista-api" / relative).read_text(encoding="utf-8")
        assert "service._" not in source
        assert "._profile_registry" not in source
        assert "._imported_schema_registry" not in source
        assert "._profile_loader" not in source
        assert "._metadata_loader" not in source


# -- 20. Desktop profile definitions remain byte-identical -------------------

def test_desktop_profile_definitions_remain_byte_identical() -> None:
    definitions_dir = _PROJECT_ROOT / "profiles" / "definitions"
    before = {path.name: path.read_bytes() for path in definitions_dir.glob("*.json")}

    session_id = _new_session_id()
    client.post("/profiles/import", headers=_headers(session_id), files={"file": ("p.json", _full_profile_payload("IntegrityCheck"), "application/json")})
    draft_id = client.post("/profiles/drafts/from-profile/ESIP Sales", headers=_headers(session_id)).json()["draft_id"]
    client.patch(f"/profiles/drafts/{draft_id}", headers=_headers(session_id), json={"required_columns": []})
    client.post(f"/profiles/drafts/{draft_id}/register", headers=_headers(session_id))

    after = {path.name: path.read_bytes() for path in definitions_dir.glob("*.json")}
    assert before == after
