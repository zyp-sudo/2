"""Email service tests — SMTP config, templates, capture mode, encryption."""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest

os.environ["APP_ENV"] = "development"
os.environ["EMAIL_DELIVERY_MODE"] = "capture"


class FakeRow:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakeConn:
    def __init__(self, fetchone=None, scalar=0, fetchall=None):
        self._fo = fetchone
        self._sc = scalar
        self._fa = fetchall or []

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

    def commit(self):
        pass


@pytest.fixture(autouse=True)
def _reset_env():
    yield
    os.environ["EMAIL_DELIVERY_MODE"] = "capture"
    os.environ["APP_ENV"] = "development"


# =========================================================================
# Config resolution
# =========================================================================


def test_get_effective_config_capture_mode():
    """In development, capture mode is allowed."""
    from app.services.email_service import get_effective_email_config

    config = get_effective_email_config()
    assert "delivery_mode" in config
    assert config["delivery_mode"] in ("capture", "smtp")


def test_production_capture_allowed():
    """Capture mode is now allowed in production (personal-email workflow)."""
    from app.services.email_service import get_effective_email_config

    os.environ["APP_ENV"] = "production"
    os.environ["EMAIL_DELIVERY_MODE"] = "capture"
    try:
        # Should NOT raise — capture mode is valid in all environments
        config = get_effective_email_config()
        assert config["delivery_mode"] == "capture"
    finally:
        os.environ["APP_ENV"] = "development"


def test_production_none_security_rejected():
    """SMTP_SECURITY=none must be rejected in production."""
    from app.services.email_service import get_effective_email_config

    os.environ["APP_ENV"] = "production"
    os.environ["EMAIL_DELIVERY_MODE"] = "smtp"
    os.environ["SMTP_SECURITY"] = "none"
    try:
        with patch(
            "app.services.email_service.engine.connect",
            return_value=FakeConn(fetchone=None),
        ):
            with pytest.raises(RuntimeError, match="none"):
                get_effective_email_config()
    finally:
        os.environ["APP_ENV"] = "development"
        os.environ["EMAIL_DELIVERY_MODE"] = "capture"
        os.environ["SMTP_SECURITY"] = "starttls"


# =========================================================================
# Email templates
# =========================================================================


def test_verification_code_html_has_code():
    from app.services.email_service import _render_verification_code_html

    html = _render_verification_code_html("123456", "register", "注册 TalentMatch 账号")
    assert "123456" in html
    assert "TalentMatch" in html
    assert "注册" in html


def test_verification_code_text_has_code():
    from app.services.email_service import _render_verification_code_text

    text = _render_verification_code_text("123456", "register", "注册 TalentMatch 账号")
    assert "123456" in text
    assert "TalentMatch" in text


def test_register_vs_reset_subject_differ():
    from app.services.email_service import _build_verification_code_message

    config = {
        "from_email": "test@test.com",
        "from_name": "Test",
        "reply_to": "",
        "host": "smtp.test.com",
    }
    msg_reg = _build_verification_code_message(
        config, "user@test.com", "123456", "register", "注册"
    )
    msg_pwd = _build_verification_code_message(
        config, "user@test.com", "123456", "password_reset", "重置密码"
    )
    assert "注册" in str(msg_reg["Subject"])
    assert "重置密码" in str(msg_pwd["Subject"])
    assert str(msg_reg["Subject"]) != str(msg_pwd["Subject"])


def test_test_email_does_not_contain_secret():
    from app.services.email_service import _render_test_email_html

    html = _render_test_email_html("smtp.qq.com", "admin@test.com")
    assert "授权码" not in html
    assert "password" not in html.lower()


def test_html_escaping():
    from app.services.email_service import _escape

    assert "&lt;script&gt;" in _escape("<script>")
    assert "&amp;" in _escape("&")


# =========================================================================
# Capture mode
# =========================================================================


def test_send_verification_code_capture_mode(monkeypatch):
    """In capture mode, no real SMTP connection is made."""
    from app.services.email_service import send_verification_code_email

    os.environ["EMAIL_DELIVERY_MODE"] = "capture"
    os.environ["APP_ENV"] = "development"

    conn = FakeConn(fetchone=None)
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn)

    success, msg, mode = send_verification_code_email(
        "test@example.com", "123456", "register"
    )
    assert success
    assert mode == "capture"
    assert "capture" in msg.lower()


def test_send_test_email_capture_mode(monkeypatch):
    """Test email in capture mode returns success without sending."""
    from app.services.email_service import send_test_email

    os.environ["EMAIL_DELIVERY_MODE"] = "capture"
    os.environ["APP_ENV"] = "development"

    conn = FakeConn(fetchone=None)
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn)

    success, msg, mode = send_test_email("admin@test.com")
    assert success
    assert mode == "capture"


def test_send_test_email_reports_missing_smtp_host(monkeypatch):
    """Configuration errors are returned to the admin instead of a generic 503."""
    from app.services import email_service

    config = {
        "delivery_mode": "smtp",
        "host": "",
        "port": 465,
        "security": "ssl",
        "username": "sender@example.com",
        "auth_secret": "app-password",
        "from_email": "sender@example.com",
        "from_name": "TalentMatch",
        "reply_to": "",
        "timeout": 1,
    }
    monkeypatch.setattr(
        email_service,
        "get_effective_email_config",
        lambda: config,
    )

    success, message, mode = email_service.send_test_email("admin@example.com")

    assert success is False
    assert mode == "smtp"
    assert message == "SMTP 服务器未配置"


# =========================================================================
# Settings management
# =========================================================================


def test_get_email_settings_for_admin_no_secret():
    """Admin settings endpoint never returns raw auth secret."""
    from app.services.email_service import get_email_settings_for_admin

    conn = FakeConn(fetchone=None)
    with patch("app.db.session.engine.connect", return_value=conn):
        settings = get_email_settings_for_admin()

    assert "auth_secret_configured" in settings
    assert "auth_secret_preview" in settings
    # Raw secret should NEVER be in the response
    assert "smtp_auth_secret" not in settings or settings.get("smtp_auth_secret") is None


# =========================================================================
# Audit logging
# =========================================================================


def test_write_audit_log_success(monkeypatch):
    """Audit log writes without error."""
    from app.services.email_service import write_audit_log

    conn = FakeConn()
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn)

    # Should not raise
    write_audit_log(
        admin_id=1,
        admin_name="管理员",
        action="email_test_send",
        target_type="email_test",
        target_masked="test@example.com",
        result="success",
        detail="测试邮件发送成功",
    )


# =========================================================================
# Cleanup
# =========================================================================


def test_cleanup_expired_codes(monkeypatch):
    """Cleanup function runs without error."""
    from app.services.auth_codes import cleanup_expired_codes

    class CleanupFakeConn:
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def execute(self, *a, **kw):
            self._last = (str(a[0]), kw.get("params", {}))
            return self
        def commit(self): pass
        rowcount = 0

    conn = CleanupFakeConn()
    monkeypatch.setattr("app.db.session.engine.connect", lambda: conn)

    result = cleanup_expired_codes()
    assert "ciphertext_cleared" in result
    assert "metadata_deleted" in result
