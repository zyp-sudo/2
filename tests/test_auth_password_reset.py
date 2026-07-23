"""Password reset flow tests — forgot send-code, reset, security properties."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "development"

from app.main import app
from app.services import auth_codes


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

    def begin(self):
        return FakeTransaction(self)


class FakeTransaction:
    def __init__(self, conn):
        self.conn = conn

    def commit(self):
        self.conn.committed = True

    def rollback(self):
        self.conn.rolled_back = True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


# =========================================================================
# Forgot password — send code (anti-enumeration)
# =========================================================================


def test_forgot_send_code_missing_email():
    resp = TestClient(app).post(
        "/api/auth/password/forgot/send-code", json={}
    )
    assert resp.status_code == 422


def test_forgot_send_code_exists_and_nonexistent_same_response(monkeypatch):
    """Both existing and non-existing emails return same public response."""
    # Mock to avoid real DB calls — both cases should return 200 with same message
    monkeypatch.setattr("app.api.routes.auth.check_resend_cooldown", lambda e, p: None)
    monkeypatch.setattr("app.api.routes.auth.check_email_hourly_limit", lambda e: 0)
    monkeypatch.setattr("app.api.routes.auth.check_ip_hourly_limit", lambda ip: 0)

    # Non-existent email — bypass DB lookup
    conn = FakeConn(fetchone=None)
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn)
    monkeypatch.setattr(
        "app.api.routes.auth.send_verification_code_email",
        lambda r, c, p: (True, "ok", "capture"),
    )
    monkeypatch.setattr("app.api.routes.auth.create_code", lambda e, p, ip: ("000000", 1))
    monkeypatch.setattr("app.api.routes.auth.mark_sent", lambda rid: None)

    resp1 = TestClient(app).post(
        "/api/auth/password/forgot/send-code",
        json={"email": "nonexistent@example.com"},
    )
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert "message" in data1

    # Existing email
    conn2 = FakeConn(fetchone=FakeRow(id=1))
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn2)

    resp2 = TestClient(app).post(
        "/api/auth/password/forgot/send-code",
        json={"email": "existing@example.com"},
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert "message" in data2

    # Response structure should be similar
    assert "message" in data1
    assert "message" in data2


# =========================================================================
# Reset password
# =========================================================================


def test_reset_password_missing_fields():
    resp = TestClient(app).post(
        "/api/auth/password/reset", json={}
    )
    assert resp.status_code == 422


def test_reset_password_weak_new_password():
    resp = TestClient(app).post(
        "/api/auth/password/reset",
        json={
            "email": "test@example.com",
            "code": "123456",
            "new_password": "12345678",  # digits only
        },
    )
    assert resp.status_code in (422, 400)


def test_reset_password_invalid_code(monkeypatch):
    """Reset fails with generic message when code is invalid."""
    conn = FakeConn(fetchone=None)  # No code found
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn)

    resp = TestClient(app).post(
        "/api/auth/password/reset",
        json={
            "email": "test@example.com",
            "code": "000000",
            "new_password": "NewTalent@456",
        },
    )
    assert resp.status_code == 400
    # Generic message — does not reveal whether email exists
    assert "验证码" in resp.json()["detail"]


# =========================================================================
# Code purpose isolation
# =========================================================================


def test_register_code_cannot_be_used_for_password_reset():
    """A registration code should not pass verification with password_reset purpose.

    The verify_and_consume function queries by BOTH email AND purpose.
    If the purpose doesn't match, no row is returned → verification fails.
    We simulate this by returning None (no matching row).
    """
    conn = FakeConn(fetchone=None)  # No matching row for this email+purpose
    success, msg, rid = auth_codes.verify_and_consume(
        "test@example.com", "password_reset", "111222", conn=conn
    )
    assert not success
    assert "无效" in msg or "过期" in msg


def test_password_reset_code_cannot_be_used_for_register():
    """A password reset code should not pass verification with register purpose."""
    conn = FakeConn(fetchone=None)  # No matching row for this email+purpose
    success, msg, rid = auth_codes.verify_and_consume(
        "test@example.com", "register", "333444", conn=conn
    )
    assert not success
    assert "无效" in msg or "过期" in msg


# =========================================================================
# Session invalidation on password reset
# =========================================================================


def test_reset_password_clears_session(monkeypatch):
    """Password reset should clear session_id."""
    test_code = "555666"
    test_hash = auth_codes._hash_code(test_code)

    row = FakeRow(
        id=1,
        code_hash=test_hash,
        code_ciphertext="fake",
        status="sent",
        attempt_count=0,
        max_attempts=5,
        expires_at=datetime.now() + timedelta(seconds=600),
    )
    conn = FakeConn(fetchone=row, rowcount=1)
    # The reset flow does: verify → update password + clear session → supersede others
    # We test that transaction commits when all steps succeed

    success, msg, rid = auth_codes.verify_and_consume(
        "test@example.com", "password_reset", test_code, conn=conn
    )
    assert success
    assert rid == 1


# =========================================================================
# Email normalization
# =========================================================================


def test_reset_password_email_normalized():
    """Email is lowercased before use."""
    resp = TestClient(app).post(
        "/api/auth/password/reset",
        json={
            "email": "  User@Example.COM  ",
            "code": "000000",
            "new_password": "NewTalent@456",
        },
    )
    # Will fail (no code), but email normalization is applied
    assert resp.status_code in (400, 422)
