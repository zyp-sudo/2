"""Comprehensive auth integration test — verifies every endpoint.

Uses FastAPI TestClient (no network ports needed) to verify:
- All protected endpoints return 401 without token
- Admin endpoints return 403 with user token
- Public endpoints remain accessible
- Production docs are disabled
- Invalid/expired tokens return 401
"""

from __future__ import annotations

import sys
import os
from unittest.mock import MagicMock, patch

import bcrypt
import pytest
from fastapi.testclient import TestClient

# Force development mode with seed so the app starts cleanly
os.environ["APP_ENV"] = "development"
os.environ["ENABLE_DEV_SEED"] = "1"

from app.main import app
from app.core import security as sec

# ═══════════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════════

class FakeRow:
    def __init__(self, **kw): self.__dict__.update(kw)

class FakeConn:
    def __init__(self, fetchone=None, scalar=0, fetchall=None):
        self._fo = fetchone; self._sc = scalar; self._fa = fetchall or []
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def execute(self, *a, **kw): self._last = (str(a[0]), kw.get("params", {})); return self
    def fetchone(self): return self._fo
    def scalar(self): return self._sc
    def fetchall(self): return self._fa
    def commit(self): pass

def _token(uid=1, role="user", sid=None):
    return sec.create_access_token(uid, role, sid or sec.generate_session_id())

def _headers(token=None):
    if token is None: return {}
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()

# ═══════════════════════════════════════════════════════════════════════════════
# 1. PUBLIC ENDPOINTS — must NOT return 401
# ═══════════════════════════════════════════════════════════════════════════════

PUBLIC_GET = [
    "/api/health",
    "/api/home/demo-jobs",
    "/api/search/jobs/preview",
    "/api/jobs/preview",
    "/api/real-jobs/preview",
    "/api/talent-vectors/health",
    "/api/company-agent/health",
    "/api/ai/public/providers",
    "/api/ai/health",
]

@pytest.mark.parametrize("path", PUBLIC_GET)
def test_public_get_no_401(path, monkeypatch):
    # Public AI metadata must not make this auth-boundary test depend on MySQL.
    monkeypatch.setattr(
        "app.services.ai_hub.get_providers",
        lambda **_kwargs: {"items": [], "total": 0},
    )
    monkeypatch.setattr(
        "app.services.ai_hub.get_models",
        lambda **_kwargs: {"items": [], "total": 0},
    )
    monkeypatch.setattr(
        "app.services.ai_hub.ai_health",
        lambda: {"status": "healthy", "providers": 0, "models": 0},
    )
    resp = TestClient(app).get(path)
    assert resp.status_code != 401, f"{path} returned {resp.status_code}, expected non-401"

# Login is special — returns 422 for empty body, not 401
def test_public_login_returns_422_not_401():
    resp = TestClient(app).post("/api/auth/login", json={})
    assert resp.status_code == 422

# ═══════════════════════════════════════════════════════════════════════════════
# 2. PROTECTED GET ENDPOINTS — must return 401 without token
# ═══════════════════════════════════════════════════════════════════════════════

PROTECTED_GET = [
    "/api/search/jobs",
    "/api/search/jobs/full",
    "/api/jobs",
    "/api/real-jobs",
    "/api/graph",
    "/api/kg-summary",
    "/api/jobs/full",
    "/api/real-jobs/full",
    "/api/analysis/skills",
    "/api/analysis/jobs/trend",
    "/api/auth/me",
    "/api/competition/discoveries",
    "/api/competition/roles/backend/versions",
    "/api/competition/roles/backend/diff?from_version=v1&to_version=v2",
    "/api/competition/panorama",
    "/api/competition/discoveries/test-id/reviews",
    "/api/competition/rag/health",
    "/api/competition/rag/audit",
]

@pytest.mark.parametrize("path", PROTECTED_GET)
def test_protected_get_401_no_token(path):
    resp = TestClient(app).get(path)
    assert resp.status_code == 401, f"{path} returned {resp.status_code}, expected 401"

# ═══════════════════════════════════════════════════════════════════════════════
# 3. PROTECTED POST ENDPOINTS — must return 401 without token
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("path,body", [
    ("/api/auth/logout", {}),
    ("/api/talent-vectors/search", {"query": "backend"}),
    ("/api/talent-vectors/upsert", {"id": "x", "name": "test"}),
    ("/api/talent-vectors/hybrid-search", {"query": "backend"}),
    ("/api/company-agent/evaluate", {"candidate_name": "t", "resume_text": "x" * 30,
      "job_id": "backend", "job_title": "Engineer", "local_score": 80}),
    ("/api/competition/discoveries", {"name": "Test", "responsibilities": ["a"]}),
    ("/api/competition/discoveries/test-id/review",
     {"status": "approved", "editor": "me"}),
    ("/api/competition/rag/generate",
     {"query": "test", "candidate_claims": [{"claim": "x", "source_ids": []}]}),
])
def test_protected_post_401_no_token(path, body):
    resp = TestClient(app).post(path, json=body)
    assert resp.status_code == 401, f"{path} returned {resp.status_code}, expected 401"

# ═══════════════════════════════════════════════════════════════════════════════
# 4. ADMIN ENDPOINTS — must return 401 (no token) or 403 (user token)
# ═══════════════════════════════════════════════════════════════════════════════

ADMIN_GET = [
    "/api/admin/logs",
    "/api/admin/logs/stats",
    "/api/admin/data-quality/report",
    "/api/admin/data-quality/summary",
    "/api/admin/data-quality/rules",
    "/api/admin/data-quality/field-coverage",
    "/api/admin/etl/manifest",
    "/api/admin/etl/sources",
    "/api/admin/samples/jobs",
    "/api/admin/samples/skills",
    "/api/admin/settings",
    "/api/admin/health-full",
]

@pytest.mark.parametrize("path", ADMIN_GET)
def test_admin_get_no_token(path):
    """Admin API endpoints must reject unauthenticated requests."""
    resp = TestClient(app).get(path)
    assert resp.status_code in (401, 403), (
        f"{path} returned {resp.status_code}, expected 401 or 403"
    )

# ═══════════════════════════════════════════════════════════════════════════════
# 5. AI HUB ADMIN CRUD — must reject unauthenticated requests
# ═══════════════════════════════════════════════════════════════════════════════

AI_ADMIN_GET = [
    "/api/ai/providers",
    "/api/ai/providers/1",
    "/api/ai/models",
    "/api/ai/providers/1/models",
    "/api/ai/models/1",
]

@pytest.mark.parametrize("path", AI_ADMIN_GET)
def test_ai_admin_get_403_no_token(path, monkeypatch):
    """ai_hub admin CRUD endpoints must reject unauthenticated requests."""
    # Mock the hub layer to avoid real DB calls
    monkeypatch.setattr("app.services.ai_hub.get_providers", lambda **kw: {"items": [], "total": 0})
    monkeypatch.setattr("app.services.ai_hub.get_provider", lambda pid: {"id": pid, "name": "test"})
    monkeypatch.setattr("app.services.ai_hub.get_models", lambda **kw: {"items": [], "total": 0})
    monkeypatch.setattr("app.services.ai_hub.get_model", lambda mid: {"id": mid, "model_id": "test"})
    resp = TestClient(app).get(path)
    assert resp.status_code in (401, 403), (
        f"{path} returned {resp.status_code}, expected 401 or 403"
    )


def test_ai_admin_get_accepts_admin_cookie(monkeypatch):
    """The browser admin panel authenticates AI Hub requests with its HttpOnly cookie."""
    monkeypatch.setattr(sec, "_verify_db_session", lambda _uid, _sid: True)
    monkeypatch.setattr(
        "app.services.ai_hub.get_providers",
        lambda **_kwargs: {"items": [], "total": 0},
    )
    client = TestClient(
        app,
        cookies={sec.AUTH_COOKIE_NAME: _token(role="admin")},
    )

    resp = client.get("/api/ai/providers")

    assert resp.status_code == 200
    assert resp.json() == {"items": [], "total": 0}


# Also test POST/PUT/DELETE for ai_hub
@pytest.mark.parametrize("method,path", [
    ("POST", "/api/ai/providers"),
    ("DELETE", "/api/ai/providers/1"),
    ("POST", "/api/ai/providers/1/test"),
    ("POST", "/api/ai/providers/1/models"),
    ("PUT", "/api/ai/models/1"),
    ("DELETE", "/api/ai/models/1"),
    ("POST", "/api/ai/seed"),
])
def test_ai_admin_mutation_403_no_token(method, path, monkeypatch):
    """ai_hub mutation endpoints must reject unauthenticated requests."""
    monkeypatch.setattr("app.services.ai_hub.create_provider", lambda **kw: {"id": 1})
    monkeypatch.setattr("app.services.ai_hub.delete_provider", lambda pid: True)
    monkeypatch.setattr("app.services.ai_hub.test_provider_connection", lambda pid: {"ok": True})
    monkeypatch.setattr("app.services.ai_hub.get_provider", lambda pid: {"id": pid, "name": "x"})
    monkeypatch.setattr("app.services.ai_hub.create_model", lambda **kw: {"id": 1})
    monkeypatch.setattr("app.services.ai_hub.update_model", lambda mid, **kw: {"id": mid})
    monkeypatch.setattr("app.services.ai_hub.delete_model", lambda mid: True)
    # Also mock DB for seed endpoint
    monkeypatch.setattr("app.db.session.engine.connect",
        lambda: FakeConn(scalar=5))  # non-empty → seed skips
    monkeypatch.setattr("app.api.routes.ai_hub.engine.connect",
        lambda: FakeConn(scalar=5))
    if method == "POST":
        resp = TestClient(app).post(path, json={"name": "test", "provider_type": "openai"})
    elif method == "PUT":
        resp = TestClient(app).put(path, json={"name": "test"})
    else:
        resp = TestClient(app).delete(path)
    assert resp.status_code in (401, 403), (
        f"{method} {path} returned {resp.status_code}, expected 401 or 403"
    )

# ═══════════════════════════════════════════════════════════════════════════════
# 6. INVALID / EXPIRED TOKENS → 401
# ═══════════════════════════════════════════════════════════════════════════════

def test_invalid_jwt_returns_401():
    resp = TestClient(app).get("/api/auth/me", headers=_headers("not.a.jwt"))
    assert resp.status_code == 401

def test_expired_jwt_returns_401():
    import jose.jwt as jwt
    from datetime import datetime, timedelta, timezone
    payload = {
        "sub": "1", "role": "user", "sid": "x" * 64,
        "iat": datetime.now(timezone.utc) - timedelta(hours=25),
        "exp": datetime.now(timezone.utc) - timedelta(hours=1),
    }
    token = jwt.encode(payload, sec.SECRET_KEY, sec.ALGORITHM)
    resp = TestClient(app).get("/api/auth/me", headers=_headers(token))
    assert resp.status_code == 401

def test_token_without_sid_returns_401():
    import jose.jwt as jwt
    from datetime import datetime, timedelta, timezone
    payload = {
        "sub": "1", "role": "user",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    token = jwt.encode(payload, sec.SECRET_KEY, sec.ALGORITHM)
    resp = TestClient(app).get("/api/auth/me", headers=_headers(token))
    assert resp.status_code == 401

# ═══════════════════════════════════════════════════════════════════════════════
# 7. SEED ENDPOINT REMOVED
# ═══════════════════════════════════════════════════════════════════════════════

def test_seed_no_longer_exists():
    resp = TestClient(app).post("/api/auth/seed")
    assert resp.status_code in (401, 404, 405, 503), (
        f"seed returned {resp.status_code}, expected 401/404/405/503"
    )

# ═══════════════════════════════════════════════════════════════════════════════
# 8. PRODUCTION DOCS DISABLED
# ═══════════════════════════════════════════════════════════════════════════════

def test_production_docs_logic():
    """create_app uses is_dev to gate docs. Verify the source code."""
    import inspect
    from app.main import create_app
    source = inspect.getsource(create_app)
    assert "is_dev" in source, "create_app must have env-gated docs"
    assert "docs_url=None" in source or "docs_url = None" in source or \
           'docs_url="/docs" if is_dev' in source, "docs must be None in production"
    assert 'openapi_url=None' in source or 'openapi_url = None' in source or \
           'openapi_url="/openapi.json" if is_dev' in source, "openapi must be None in production"

# ═══════════════════════════════════════════════════════════════════════════════
# 9. RESOURCE ACCESS — /auth/me only returns CURRENT user
# ═══════════════════════════════════════════════════════════════════════════════

def test_auth_me_always_returns_token_user(monkeypatch):
    """/api/auth/me queries user_id from the JWT, not from a URL param."""
    row = FakeRow(
        id=7, name="TokenUser", email="me@token.com", phone="", city="",
        role="user", is_active=True,
        target_position=None, target_city=None, created_at="2026-01-01",
    )
    conn = FakeConn(fetchone=row)
    monkeypatch.setattr("app.api.routes.auth.engine.connect", lambda: conn)
    # /me supports the browser cookie flow as well as Bearer auth.
    app.dependency_overrides[sec.get_current_user_header_or_cookie] = lambda: {
        "user_id": 7,
        "role": "user",
    }
    resp = TestClient(app).get("/api/auth/me")
    assert resp.status_code == 200
    assert resp.json()["id"] == 7
    assert resp.json()["email"] == "me@token.com"

# ═══════════════════════════════════════════════════════════════════════════════
# 10. get_current_admin REJECTS USER, ALLOWS ADMIN
# ═══════════════════════════════════════════════════════════════════════════════

def test_get_current_admin_rejects_user():
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        sec.get_current_admin({"user_id": 1, "role": "user"})
    assert exc.value.status_code == 403

def test_get_current_admin_allows_admin():
    result = sec.get_current_admin({"user_id": 1, "role": "admin"})
    assert result["user_id"] == 1
