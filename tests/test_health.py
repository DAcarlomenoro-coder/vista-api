"""WEB-002: health endpoint, CORS wiring, and empty router structure."""

from fastapi.testclient import TestClient

from vista_api.main import app

client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["environment"] == "development"


def test_health_confirms_desktop_domain_is_importable() -> None:
    """Proves WEB-002's core reuse claim: the Desktop's metadata package is
    importable through this API's sys.path bootstrap, with zero domain
    logic duplicated here."""
    response = client.get("/health")

    assert response.json()["desktop_domain_importable"] is True


def test_health_never_exposes_a_filesystem_path() -> None:
    response = client.get("/health")

    assert "vista_desktop_path" not in response.json()
    assert "/Users/" not in response.text


def test_cors_headers_present_for_allowed_origin() -> None:
    response = client.get("/health", headers={"Origin": "http://localhost:3000"})

    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_still_unimplemented_routers_expose_no_endpoints() -> None:
    """validation/reports routers are mounted (include_router was called for
    each) but define zero routes yet -- metadata (WEB-003), profiles
    (WEB-004), and datasets/jobs (WEB-007) have since gained real endpoints,
    so only the two routers still awaiting their own package are asserted here.

    Asserted behaviorally via the TestClient rather than by inspecting
    app.routes: a mounted-but-empty APIRouter has no matching route for any
    path under its prefix, so every request there 404s exactly like an
    unmounted path would -- the one version-independent way to observe
    "no endpoint exists here yet".
    """
    for prefix in ("/validation", "/reports"):
        response = client.get(prefix)
        assert response.status_code == 404, f"{prefix} unexpectedly has a route already"
