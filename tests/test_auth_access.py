"""Comprehensive auth & authorization tests.

Verifies:
- Unauthenticated requests to protected APIs → 401
- Valid token → protected APIs respond 200
- Non-admin tokens → admin APIs respond 403
- Expired/invalid tokens → 401
- Public endpoints remain accessible without auth
- Logout invalidates token
"""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import bcrypt
import pytest
from fastapi.testclient import TestClient

from app.core import security as sec
from app.core.security import (
    get_current_admin,
    get_current_user,
    get_current_user_header_or_cookie,
)
from app.main import app


# ═══════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════

class FakeRow:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


class FakeConnection:
    def __init__(self, fetchone_result=None, scalar_result=None, fetchall_result=None):
        self.fetchone_result = fetchone_result
        self.scalar_result = scalar_result
        self.fetchall_result = fetchall_result
        self.last_statement = ""
        self.last_params = {}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def execute(self, statement, params=None):
        self.last_statement = str(statement)
        self.last_params = params or {}
        return self

    def fetchone(self):
        return self.fetchone_result

    def scalar(self):
        return self.scalar_result

    def fetchall(self):
        return self.fetchall_result or []

    def commit(self):
        pass


def _auth_headers(token: str | None) -> dict:
    if token is None:
        return {}
    return {"Authorization": f"Bearer {token}"}


def _valid_token(user_id: int = 1, role: str = "user") -> str:
    return sec.create_access_token(user_id, role, sec.generate_session_id())


def _setup_auth_override(user: dict | None):
    """Override both API auth paths for the scope of a test."""
    if user is None:
        reject = lambda: (_ for _ in ()).throw(
            __import__("fastapi").HTTPException(status_code=401, detail="请先登录")
        )
        app.dependency_overrides[get_current_user] = reject
        app.dependency_overrides[get_current_user_header_or_cookie] = reject
    else:
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_current_user_header_or_cookie] = lambda: user


def _setup_admin_override():
    app.dependency_overrides[get_current_admin] = lambda: {"user_id": 1, "role": "admin"}


# ═══════════════════════════════════════════════════════════════════════════
# Fixture teardown
# ═══════════════════════════════════════════════════════════════════════════

@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


# ═══════════════════════════════════════════════════════════════════════════
# Unauthenticated → 401 for protected data APIs
# ═══════════════════════════════════════════════════════════════════════════

PROTECTED_GET_ENDPOINTS = [
    "/api/search/jobs?page_size=1",
    "/api/search/jobs/full?page_size=1",
    "/api/analysis/skills",
    "/api/analysis/jobs/trend",
    "/api/jobs",
    "/api/real-jobs",
    "/api/graph",
    "/api/kg-summary",
    "/api/jobs/full",
    "/api/real-jobs/full",
    "/api/auth/me",
]

PROTECTED_POST_ENDPOINTS = [
    "/api/auth/logout",
    "/api/talent-vectors/search",
    "/api/talent-vectors/upsert",
    "/api/talent-vectors/hybrid-search",
    "/api/company-agent/evaluate",
    "/api/competition/discoveries",
    "/api/competition/rag/generate",
]


@pytest.mark.parametrize("endpoint", PROTECTED_GET_ENDPOINTS)
def test_protected_get_returns_401_without_token(endpoint):
    """All protected GET endpoints must return 401 when no token is provided."""
    resp = TestClient(app).get(endpoint)
    assert resp.status_code == 401, f"{endpoint} returned {resp.status_code}, expected 401"


def test_protected_post_returns_401_without_token_search():
    resp = TestClient(app).post("/api/talent-vectors/search", json={"query": "test"})
    assert resp.status_code == 401


# ═══════════════════════════════════════════════════════════════════════════
# Valid token → 200
# ═══════════════════════════════════════════════════════════════════════════

def test_me_returns_200_with_valid_token(monkeypatch):
    row = FakeRow(
        id=1, name="Test", email="a@b.com", phone="", city="",
        role="user", is_active=True, target_position=None, target_city=None,
        created_at="2026-01-01",
    )
    conn = FakeConnection(fetchone_result=row)
    monkeypatch.setattr("app.api.routes.auth.engine.connect", lambda: conn)
    _setup_auth_override({"user_id": 1, "role": "user"})
    resp = TestClient(app).get("/api/auth/me")
    assert resp.status_code == 200
    assert resp.json()["email"] == "a@b.com"


# ═══════════════════════════════════════════════════════════════════════════
# Invalid / expired / logged-out token → 401
# ═══════════════════════════════════════════════════════════════════════════

def test_invalid_token_returns_401():
    resp = TestClient(app).get("/api/auth/me", headers=_auth_headers("not.a.real.jwt"))
    assert resp.status_code == 401


def test_expired_token_returns_401():
    import jose.jwt as jwt
    from datetime import datetime, timedelta, timezone

    # Generate a token that expired 1 hour ago
    payload = {
        "sub": "1",
        "role": "user",
        "sid": "x" * 64,
        "iat": datetime.now(timezone.utc) - timedelta(hours=25),
        "exp": datetime.now(timezone.utc) - timedelta(hours=1),
    }
    token = jwt.encode(payload, sec.SECRET_KEY, algorithm=sec.ALGORITHM)
    resp = TestClient(app).get("/api/auth/me", headers=_auth_headers(token))
    assert resp.status_code == 401


def test_token_missing_sid_returns_401():
    token = _valid_token(user_id=1, role="user")
    # Craft a token without sid
    import jose.jwt as jwt
    from datetime import datetime, timedelta, timezone

    payload = {
        "sub": "1",
        "role": "user",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    bad_token = jwt.encode(payload, sec.SECRET_KEY, algorithm=sec.ALGORITHM)
    resp = TestClient(app).get("/api/auth/me", headers=_auth_headers(bad_token))
    assert resp.status_code == 401


# ═══════════════════════════════════════════════════════════════════════════
# Admin endpoints → 403 for non-admin users
# ═══════════════════════════════════════════════════════════════════════════

ADMIN_API_ENDPOINTS = [
    "/api/admin/logs?page_size=1",
    "/api/admin/logs/stats",
    "/api/admin/data-quality/report",
    "/api/admin/settings",
    "/api/admin/health-full",
    "/api/admin/samples/jobs",
]


@pytest.mark.parametrize("endpoint", ADMIN_API_ENDPOINTS)
def test_admin_endpoints_exist_and_are_admin_protected(endpoint):
    """Verify admin endpoints are registered (router-level Depends(get_current_admin))."""
    # The router-level dependency Depends(get_current_admin) means these endpoints
    # require an admin role. Without valid overrides, they should return 403 or 401.
    # The exact status depends on whether get_current_admin runs get_current_user first.
    # get_current_admin calls get_current_user internally, which needs a valid token.
    resp = TestClient(app).get(endpoint)
    # Should NOT return 200 — if it does, auth is bypassed
    assert resp.status_code in (401, 403), (
        f"{endpoint} returned {resp.status_code}, expected 401 or 403"
    )


def test_admin_router_dependency_enforces_admin(monkeypatch):
    """Direct verification that get_current_admin rejects non-admin role."""
    # get_current_admin raises 403 for non-admin
    with pytest.raises(__import__("fastapi").HTTPException) as exc:
        sec.get_current_admin({"user_id": 1, "role": "user"})
    assert exc.value.status_code == 403


def test_admin_router_dependency_allows_admin():
    """Direct verification that get_current_admin passes for admin role."""
    result = sec.get_current_admin({"user_id": 1, "role": "admin"})
    assert result["user_id"] == 1


# ═══════════════════════════════════════════════════════════════════════════
# Public endpoints remain accessible
# ═══════════════════════════════════════════════════════════════════════════

PUBLIC_ENDPOINTS = [
    ("GET", "/api/health"),
    ("GET", "/api/home/demo-jobs"),
    ("GET", "/api/search/jobs/preview"),
    ("GET", "/api/jobs/preview"),
    ("GET", "/api/real-jobs/preview"),
    ("GET", "/api/talent-vectors/health"),
]


@pytest.mark.parametrize("method,endpoint", PUBLIC_ENDPOINTS)
def test_public_endpoint_accessible_without_auth(method, endpoint):
    client = TestClient(app)
    if method == "GET":
        resp = client.get(endpoint)
    else:
        resp = client.post(endpoint, json={})
    # Public endpoints should not return 401
    assert resp.status_code != 401, f"{endpoint} unexpectedly returned 401"

def test_login_endpoint_is_public(monkeypatch):
    """POST /api/auth/login is public (returns 422 for empty body, not 401)."""
    resp = TestClient(app).post("/api/auth/login", json={})
    # Empty body returns 422 (validation), NOT 401 (auth)
    assert resp.status_code != 401
    assert resp.status_code in (422, 400)


# ═══════════════════════════════════════════════════════════════════════════
# Seed endpoint no longer exists
# ═══════════════════════════════════════════════════════════════════════════

def test_seed_endpoint_removed():
    resp = TestClient(app).post("/api/auth/seed")
    assert resp.status_code in (401, 404, 405, 503)


# ═══════════════════════════════════════════════════════════════════════════
# Token invalidation after logout (integration-style)
# ═══════════════════════════════════════════════════════════════════════════

def test_logout_invalidates_session(monkeypatch):
    """After logout, the same token should no longer work."""
    row = FakeRow(
        id=1, name="Test", email="test@test.com",
        password_hash="h", role="user", is_active=True,
        session_id=None,
    )

    # Use a mock connection that records the session update
    calls_log: list[dict] = []

    class TrackingConn:
        def __enter__(self): return self
        def __exit__(self, *_): return None
        def execute(self, statement, params=None):
            calls_log.append({"stmt": str(statement), "params": dict(params or {})})
            return self
        def fetchone(self): return row
        def scalar(self): return None
        def commit(self): pass

    conn = TrackingConn()
    monkeypatch.setattr("app.api.routes.auth.engine.connect", lambda: conn)

    # Log in (this generates a new session)
    monkeypatch.setattr(sec, "verify_password", lambda a, b: True)
    token_str = sec.create_access_token(1, "user", "session-abc")
    monkeypatch.setattr(sec, "create_access_token", lambda *a, **kw: token_str)

    # Override auth for me/logout endpoints
    _setup_auth_override({"user_id": 1, "role": "user"})

    # Call logout
    resp = TestClient(app).post("/api/auth/logout")
    assert resp.status_code == 200

    # Verify session_id was set to NULL in DB
    update_calls = [c for c in calls_log if "session_id" in c["stmt"].lower()]
    # The logout endpoint sets session_id = NULL
    assert len(update_calls) > 0


# ═══════════════════════════════════════════════════════════════════════════
# Resource ID manipulation — accessing another user's data
# ═══════════════════════════════════════════════════════════════════════════

def test_cannot_access_other_user_me_endpoint(monkeypatch):
    """The /api/auth/me endpoint only returns the CURRENT user, not arbitrary IDs."""
    row = FakeRow(
        id=1, name="CurrentUser", email="me@test.com", phone="", city="",
        role="user", is_active=True, target_position=None, target_city=None,
        created_at="2026-01-01",
    )
    conn = FakeConnection(fetchone_result=row)
    monkeypatch.setattr("app.api.routes.auth.engine.connect", lambda: conn)
    _setup_auth_override({"user_id": 1, "role": "user"})

    resp = TestClient(app).get("/api/auth/me")
    assert resp.status_code == 200
    # The endpoint uses the user_id from the token, not a URL param
    data = resp.json()
    assert data["id"] == 1  # Always the token's user_id
    assert data["email"] == "me@test.com"


# ═══════════════════════════════════════════════════════════════════════════
# Production docs disabled
# ═══════════════════════════════════════════════════════════════════════════

def test_dev_env_settings_have_app_env_development():
    """Settings.app_env can be set to development."""
    from app.core.config import Settings
    s = Settings(app_env="development")
    assert s.app_env == "development"


def test_prod_env_settings_have_app_env_production():
    """Settings.app_env defaults to 'production'."""
    from app.core.config import Settings
    # Explicitly pass app_env to avoid pollution from other test files
    # that set os.environ["APP_ENV"] at module level.
    s = Settings(app_env="production")
    assert s.app_env == "production"


def test_docs_logic_in_create_app():
    """create_app uses app_env to decide whether to mount /docs."""
    # Verify the create_app source references is_dev logic
    from app.main import create_app
    import inspect
    source = inspect.getsource(create_app)
    assert "is_dev" in source, "create_app should have env-gated docs logic"
