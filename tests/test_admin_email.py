"""Admin email management tests — settings, test email, verification codes, reveal."""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "development"

from app.main import app
from app.core import security as sec


class FakeRow:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakeConn:
    def __init__(self, fetchone=None, scalar=0, fetchall=None, lastrowid=1, rowcount=1):
        self._fo = fetchone
        self._sc = scalar
        self._fa = fetchall or []
        self._lr = lastrowid
        self.committed = False
        self.rolled_back = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def execute(self, *a, **kw):
        self._last = (str(a[0]), kw.get("params", {}))
        return self

    def fetchone(self):
        return self._fo

    def scalar(self):
        return self._sc

    def fetchall(self):
        return self._fa

    @property
    def lastrowid(self):
        return self._lr

    @property
    def rowcount(self):
        return getattr(self, "_rc", 1)

    @rowcount.setter
    def rowcount(self, val):
        self._rc = val

    def commit(self):
        self.committed = True


def _token(uid=1, role="admin", sid=None):
    return sec.create_access_token(uid, role, sid or sec.generate_session_id())


def _admin_headers():
    token = _token(1, "admin")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


# =========================================================================
# Admin email settings — access control
# =========================================================================


def test_settings_unauthorized():
    """401 when no token provided."""
    resp = TestClient(app).get("/api/admin/email/settings")
    assert resp.status_code == 401


def test_settings_forbidden_for_non_admin(monkeypatch):
    """403 when non-admin tries to access."""
    token = _token(1, "user")
    # Override session verification for this test
    monkeypatch.setattr(sec, "_verify_db_session", lambda uid, sid: True)
    resp = TestClient(app).get(
        "/api/admin/email/settings",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403


# =========================================================================
# Admin email settings — CRUD
# =========================================================================


def test_get_settings_returns_public_safe_data(monkeypatch):
    """GET settings never returns raw auth secret."""
    import datetime

    row = FakeRow(
        id=1,
        enabled=True,
        smtp_host="smtp.test.com",
        smtp_port=587,
        smtp_security="starttls",
        smtp_username="user@test.com",
        smtp_auth_secret_encrypted="encrypted-blob",
        from_email="noreply@test.com",
        from_name="Test",
        reply_to="",
        timeout_seconds=10,
        updated_at=datetime.datetime.now(),
        updated_by="管理员",
    )
    # get_email_settings_for_admin creates its own connection, so mock engine
    monkeypatch.setattr("app.db.session.engine.connect", lambda: FakeConn(fetchone=row))
    monkeypatch.setattr(sec, "_verify_db_session", lambda uid, sid: True)
    monkeypatch.setattr(
        "app.services.email_service.get_effective_email_config",
        lambda: {
            "host": "smtp.test.com", "port": 587, "security": "starttls",
            "username": "user@test.com", "auth_secret": "test-secret-1234",
            "from_email": "noreply@test.com", "from_name": "Test",
            "reply_to": "", "timeout": 10, "delivery_mode": "capture",
        },
    )

    resp = TestClient(app).get(
        "/api/admin/email/settings",
        headers=_admin_headers(),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "auth_secret_configured" in data
    assert "auth_secret_preview" in data
    # Must NOT return raw secret
    assert "test-secret" not in str(data)


# =========================================================================
# Test email
# =========================================================================


def test_test_email_requires_admin(monkeypatch):
    """Test email endpoint requires admin role."""
    monkeypatch.setattr(sec, "_verify_db_session", lambda uid, sid: True)
    resp = TestClient(app).post(
        "/api/admin/email/test",
        json={"recipient": "test@example.com"},
    )
    assert resp.status_code == 401  # No auth header


def test_test_email_requires_recipient(monkeypatch):
    """400 when no recipient provided."""
    monkeypatch.setattr(sec, "_verify_db_session", lambda uid, sid: True)
    # Need to mock settings read
    row = FakeRow(
        id=1, enabled=False,
        smtp_host="", smtp_port=587, smtp_security="starttls",
        smtp_username="", smtp_auth_secret_encrypted=None,
        from_email="noreply@test.com", from_name="Test",
        reply_to="", timeout_seconds=10,
    )
    conn = FakeConn(fetchone=row)
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn)

    resp = TestClient(app).post(
        "/api/admin/email/test",
        json={},
        headers=_admin_headers(),
    )
    assert resp.status_code == 400
    assert "邮箱" in resp.json()["detail"]


# =========================================================================
# Verification codes list — access control
# =========================================================================


def test_codes_list_requires_admin():
    resp = TestClient(app).get("/api/admin/email/verification-codes")
    assert resp.status_code == 401


def test_codes_list_no_code_in_response(monkeypatch):
    """Verification codes list never returns actual codes or ciphertext."""
    from datetime import datetime

    monkeypatch.setattr(sec, "_verify_db_session", lambda uid, sid: True)

    row = FakeRow(
        id=1,
        email="test@example.com",
        purpose="register",
        status="sent",
        attempt_count=0,
        max_attempts=5,
        expires_at=datetime.now(),
        sent_at=datetime.now(),
        consumed_at=None,
        created_at=datetime.now(),
        requested_ip_hash="abcdef1234567890",
    )
    # Mock both the count query and the data query
    class MultiFakeConn:
        def __init__(self):
            self.call_count = 0
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def execute(self, stmt, params=None):
            self.call_count += 1
            return self
        def scalar(self):
            return 1
        def fetchone(self):
            return row
        def fetchall(self):
            return [row]
        def commit(self): pass

    monkeypatch.setattr("app.db.session.engine.connect", lambda: MultiFakeConn())
    monkeypatch.setattr(
        "app.services.auth_codes.can_reveal_code", lambda rid: True
    )

    resp = TestClient(app).get(
        "/api/admin/email/verification-codes",
        headers=_admin_headers(),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    for item in data["items"]:
        assert "code" not in item
        assert "ciphertext" not in str(item).lower()
        assert "***" in item.get("email_masked", "")


# =========================================================================
# Reveal verification code — access control
# =========================================================================


def test_reveal_requires_admin():
    resp = TestClient(app).post("/api/admin/email/verification-codes/1/reveal")
    assert resp.status_code == 401


def test_reveal_returns_no_store_cache_header(monkeypatch):
    """Reveal response must have Cache-Control: no-store."""
    monkeypatch.setattr(sec, "_verify_db_session", lambda uid, sid: True)
    monkeypatch.setattr(
        "app.services.auth_codes.can_reveal_code", lambda rid: True
    )
    monkeypatch.setattr(
        "app.services.auth_codes.reveal_code",
        lambda rid: ("123456", 300, "ok"),
    )
    # Mock write_audit_log (side effect — not under test here)
    monkeypatch.setattr(
        "app.services.email_service.write_audit_log",
        lambda **kw: None,
    )
    # Mock the audit DB read inside the reveal endpoint
    row = FakeRow(email="test@example.com", purpose="register")

    class EngineMock:
        def connect(self):
            return FakeConn(fetchone=row)

    monkeypatch.setattr(
        "app.api.routes.admin.engine", EngineMock()
    )

    resp = TestClient(app).post(
        "/api/admin/email/verification-codes/1/reveal",
        headers=_admin_headers(),
    )
    assert resp.status_code == 200
    assert "no-store" in resp.headers.get("Cache-Control", "")


def test_reveal_expired_code(monkeypatch):
    """Reveal of code with cleared ciphertext returns 404."""
    monkeypatch.setattr(sec, "_verify_db_session", lambda uid, sid: True)
    monkeypatch.setattr(
        "app.services.auth_codes.can_reveal_code", lambda rid: False
    )

    resp = TestClient(app).post(
        "/api/admin/email/verification-codes/999/reveal",
        headers=_admin_headers(),
    )
    assert resp.status_code == 404


# =========================================================================
# Admin page route
# =========================================================================


def test_admin_email_page_requires_cookie():
    resp = TestClient(app, follow_redirects=False).get("/admin/email")
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/admin/login?")


def test_admin_email_page_renders_for_admin(monkeypatch):
    """The /admin/email page renders HTML for admin."""
    monkeypatch.setattr(sec, "_decode_and_verify", lambda t: {"user_id": 1, "role": "admin"})
    resp = TestClient(app).get(
        "/admin/email",
        cookies={"talentmatch_token": "fake-token"},
    )
    assert resp.status_code == 200
    assert "邮件" in resp.text
    assert resp.text.index("<label>发件邮箱") < resp.text.index("<label>SMTP 服务器")
    assert resp.text.index("<label>邮箱授权码") < resp.text.index("<label>SMTP 服务器")
    assert "根据邮箱域名<strong>自动识别</strong> SMTP 服务器" in resp.text
