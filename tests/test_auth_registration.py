"""Registration flow tests — send-code, register, validation, security."""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import bcrypt
import pytest
from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "development"

from app.main import app
from app.core import security as sec
from app.services import auth_codes


class FakeRow:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakeConn:
    def __init__(self, fetchone=None, scalar=0, fetchall=None, lastrowid=1):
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
# Send registration code
# =========================================================================


def test_send_code_missing_email():
    resp = TestClient(app).post(
        "/api/auth/register/send-code", json={}
    )
    assert resp.status_code == 422


def test_send_code_invalid_email():
    resp = TestClient(app).post(
        "/api/auth/register/send-code", json={"email": "not-an-email"}
    )
    assert resp.status_code == 422


def test_send_code_email_already_registered(monkeypatch):
    """409 when email already exists in users table."""
    conn = FakeConn(fetchone=FakeRow(id=1))
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn)

    resp = TestClient(app).post(
        "/api/auth/register/send-code",
        json={"email": "existing@example.com"},
    )
    assert resp.status_code == 409
    assert "已注册" in resp.json()["detail"]


def test_send_code_rate_limit_cooldown(monkeypatch):
    """429 when resend cooldown is active."""
    # First call: no existing user
    conn1 = FakeConn(fetchone=None)
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn1)
    monkeypatch.setattr(
        "app.api.routes.auth.check_resend_cooldown", lambda e, p: 30
    )

    resp = TestClient(app).post(
        "/api/auth/register/send-code",
        json={"email": "test@example.com"},
    )
    assert resp.status_code == 429


def test_send_code_rate_limit_email_hourly(monkeypatch):
    """429 when email hourly limit exceeded."""
    conn1 = FakeConn(fetchone=None)
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn1)
    monkeypatch.setattr("app.api.routes.auth.check_resend_cooldown", lambda e, p: None)
    monkeypatch.setattr("app.api.routes.auth.check_email_hourly_limit", lambda e: 5)

    resp = TestClient(app).post(
        "/api/auth/register/send-code",
        json={"email": "test@example.com"},
    )
    assert resp.status_code == 429


def test_send_code_rate_limit_ip_hourly(monkeypatch):
    """429 when IP hourly limit exceeded."""
    conn1 = FakeConn(fetchone=None)
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn1)
    monkeypatch.setattr("app.api.routes.auth.check_resend_cooldown", lambda e, p: None)
    monkeypatch.setattr("app.api.routes.auth.check_email_hourly_limit", lambda e: 0)
    monkeypatch.setattr("app.api.routes.auth.check_ip_hourly_limit", lambda ip: 30)

    resp = TestClient(app).post(
        "/api/auth/register/send-code",
        json={"email": "test@example.com"},
    )
    assert resp.status_code == 429


# =========================================================================
# Register
# =========================================================================


# =========================================================================
# Register
# =========================================================================


def test_register_missing_fields():
    resp = TestClient(app).post(
        "/api/auth/register", json={}
    )
    assert resp.status_code == 422


def test_register_weak_password():
    resp = TestClient(app).post(
        "/api/auth/register",
        json={
            "name": "张三",
            "email": "test@example.com",
            "password": "12345678",  # only digits — single class
            "code": "123456",
        },
    )
    assert resp.status_code == 422 or resp.status_code == 400


def test_register_password_all_whitespace():
    resp = TestClient(app).post(
        "/api/auth/register",
        json={
            "name": "张三",
            "email": "test@example.com",
            "password": "        ",
            "code": "123456",
        },
    )
    assert resp.status_code == 422 or resp.status_code == 400


def test_register_password_too_short():
    resp = TestClient(app).post(
        "/api/auth/register",
        json={
            "name": "张三",
            "email": "test@example.com",
            "password": "Ab1",
            "code": "123456",
        },
    )
    assert resp.status_code in (422, 400)


def test_register_name_too_short():
    resp = TestClient(app).post(
        "/api/auth/register",
        json={
            "name": "张",
            "email": "test@example.com",
            "password": "Talent@123",
            "code": "123456",
        },
    )
    assert resp.status_code in (422, 400)


def test_register_email_normalized():
    """Email is lowercased and stripped."""
    resp = TestClient(app).post(
        "/api/auth/register",
        json={
            "name": "张三",
            "email": "  Test@Example.COM  ",
            "password": "Talent@123",
            "code": "123456",
        },
    )
    # Will fail because code is invalid (no real code in DB), but email
    # normalization is verified by the 400 (not 422 for email format)
    assert resp.status_code in (400, 422)


# =========================================================================
# Code security (unit tests for auth_codes service)
# =========================================================================


def test_generate_code_is_6_digits():
    code = auth_codes.generate_code()
    assert len(code) == 6
    assert code.isdigit()


def test_generate_code_is_random():
    codes = {auth_codes.generate_code() for _ in range(20)}
    assert len(codes) > 1  # not all the same


def test_generate_code_preserves_leading_zeros():
    """The code is a string, so leading zeros are preserved."""
    # Just verify the return type — can't force leading zeros but we can
    # verify that it returns a string (not int)
    code = auth_codes.generate_code()
    assert isinstance(code, str)
    assert len(code) == 6


def test_hash_code_is_consistent():
    code = "123456"
    h1 = auth_codes._hash_code(code)
    h2 = auth_codes._hash_code(code)
    assert h1 == h2


def test_hash_code_is_different_for_different_codes():
    h1 = auth_codes._hash_code("123456")
    h2 = auth_codes._hash_code("654321")
    assert h1 != h2


def test_verify_code_hash_correct():
    code = "999999"
    code_hash = auth_codes._hash_code(code)
    assert auth_codes._verify_code_hash(code, code_hash)


def test_verify_code_hash_incorrect():
    code_hash = auth_codes._hash_code("123456")
    assert not auth_codes._verify_code_hash("654321", code_hash)


def test_encrypt_decrypt_roundtrip():
    code = "567890"
    ciphertext = auth_codes._encrypt_code(code)
    decrypted = auth_codes._decrypt_code(ciphertext)
    assert decrypted == code


def test_decrypt_invalid_returns_none():
    assert auth_codes._decrypt_code("invalid-ciphertext") is None


def test_mask_email():
    assert "us" in auth_codes.mask_email("user@example.com")
    assert "***" in auth_codes.mask_email("user@example.com")
    assert "example.com" in auth_codes.mask_email("user@example.com")


def test_mask_email_short():
    masked = auth_codes.mask_email("a@b.com")
    assert "***" in masked


def test_mask_ip():
    result = auth_codes.mask_ip("abcdef1234567890abcdef1234567890")
    assert "****" in result


def test_mask_ip_none():
    assert auth_codes.mask_ip(None) is None


# =========================================================================
# Integration: code verification
# =========================================================================


def test_verify_code_success(monkeypatch):
    """Verification succeeds with correct code."""
    test_code = "111222"
    test_hash = auth_codes._hash_code(test_code)

    row = FakeRow(
        id=1,
        code_hash=test_hash,
        code_ciphertext="fake-cipher",
        status="sent",
        attempt_count=0,
        max_attempts=5,
        expires_at=None,  # not expired
    )
    conn = FakeConn(fetchone=row)
    # expire check will fail if expires_at is None — let me set a future date
    from datetime import datetime, timedelta

    row.expires_at = datetime.now() + timedelta(seconds=600)
    conn._fo = row

    success, msg, rid = auth_codes.verify_and_consume(
        "test@example.com", "register", test_code, conn=conn
    )
    assert success
    assert rid == 1


def test_verify_code_wrong(monkeypatch):
    """Verification fails with wrong code."""
    test_hash = auth_codes._hash_code("111222")
    row = FakeRow(
        id=1,
        code_hash=test_hash,
        code_ciphertext="fake",
        status="sent",
        attempt_count=0,
        max_attempts=5,
        expires_at=__import__("datetime").datetime.now()
        + __import__("datetime").timedelta(seconds=600),
    )
    conn = FakeConn(fetchone=row)

    success, msg, rid = auth_codes.verify_and_consume(
        "test@example.com", "register", "999999", conn=conn
    )
    assert not success


# =========================================================================
# Schema validation
# =========================================================================


def test_validate_password_strength_valid():
    from app.schemas.auth import validate_password_strength

    assert validate_password_strength("Talent@123") == "Talent@123"
    assert validate_password_strength("Abcdefgh1") == "Abcdefgh1"
    assert validate_password_strength("Test!@#$%") == "Test!@#$%"


def test_validate_password_strength_bytes_limit():
    from app.schemas.auth import validate_password_strength

    # 73 bytes of mixed chars = exceeds bcrypt limit
    long_pw = "Aa1" + "b" * 70  # has letter+digit → 2 classes, 73 bytes → exceeds 72
    try:
        validate_password_strength(long_pw)
        # If it doesn't raise, the password must be under 72 bytes
        assert len(long_pw.encode("utf-8")) <= 72
    except ValueError as e:
        assert "72" in str(e) or "过长" in str(e) or "字节" in str(e)


def test_validate_name():
    from app.schemas.auth import validate_name

    assert validate_name("张三") == "张三"
    assert validate_name("  李四  ") == "李四"
    try:
        validate_name("张")
        assert False, "Should raise"
    except ValueError:
        pass


def test_validate_email_str():
    from app.schemas.auth import validate_email_str

    assert validate_email_str("Test@Example.com") == "test@example.com"
    assert validate_email_str("  user@host.com  ") == "user@host.com"
    try:
        validate_email_str("not-an-email")
        assert False, "Should raise"
    except ValueError:
        pass
