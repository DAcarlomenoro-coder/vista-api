"""WEB-002: SessionManager lifecycle skeleton (create/get/touch/expire)."""

import time

from vista_api.session_manager import SessionManager


def test_create_returns_a_unique_session_each_time() -> None:
    manager = SessionManager(ttl_seconds=3600)

    first = manager.create()
    second = manager.create()

    assert first.session_id != second.session_id
    assert len(manager) == 2


def test_get_returns_the_session_and_touches_last_accessed() -> None:
    manager = SessionManager(ttl_seconds=3600)
    record = manager.create()
    original_last_accessed = record.last_accessed_at

    time.sleep(0.01)
    fetched = manager.get(record.session_id)

    assert fetched is not None
    assert fetched.session_id == record.session_id
    assert fetched.last_accessed_at >= original_last_accessed


def test_get_returns_none_for_an_unknown_session_id() -> None:
    manager = SessionManager(ttl_seconds=3600)

    assert manager.get("does-not-exist") is None


def test_expired_session_is_evicted_on_get() -> None:
    manager = SessionManager(ttl_seconds=0)  # immediately expired
    record = manager.create()
    time.sleep(0.01)

    assert manager.get(record.session_id) is None
    assert len(manager) == 0  # evicted, not merely hidden


def test_evict_expired_removes_only_expired_sessions() -> None:
    manager = SessionManager(ttl_seconds=3600)
    fresh = manager.create()
    stale = manager.create()
    stale.last_accessed_at = stale.last_accessed_at.replace(year=2000)  # force expiry

    removed = manager.evict_expired()

    assert removed == 1
    assert manager.get(fresh.session_id) is not None
    assert len(manager) == 1


def test_get_current_session_dependency_creates_a_session_without_a_header() -> None:
    from fastapi import Request, Response

    from vista_api.deps import get_current_session, get_session_manager

    get_session_manager.cache_clear()
    response = Response()
    record = get_current_session(Request(scope={"type": "http"}), response, session_id=None)

    assert record is not None
    assert get_session_manager().get(record.session_id) is not None
    assert response.headers["X-VISTA-Session-Id"] == record.session_id


def test_get_current_session_dependency_reuses_a_valid_header() -> None:
    from fastapi import Request, Response

    from vista_api.deps import get_current_session, get_session_manager

    get_session_manager.cache_clear()
    manager = get_session_manager()
    existing = manager.create()

    resolved = get_current_session(Request(scope={"type": "http"}), Response(), session_id=existing.session_id)

    assert resolved.session_id == existing.session_id
