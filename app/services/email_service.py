"""Email service — SMTP sending, capture mode, settings management.

Supports:
- SMTP over SSL
- STARTTLS
- HTML + text/plain multipart
- Capture mode (development/test only)
- Encrypted SMTP auth secret storage
"""

from __future__ import annotations

import logging
import os
import smtplib
import socket
import threading
from datetime import datetime, timezone
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Any

from sqlalchemy import text

from app.db.session import engine

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Fernet helpers
# ---------------------------------------------------------------------------

from base64 import urlsafe_b64encode
from cryptography.fernet import Fernet


def _get_fernet() -> Fernet:
    raw = os.getenv("AUTH_ENCRYPTION_KEY", "")
    if not raw:
        app_env = os.getenv("APP_ENV", "production")
        if app_env in ("development", "test"):
            raw = "xh202621-auth-encryption-dev-key-change-in-production!!"
        else:
            raise RuntimeError("AUTH_ENCRYPTION_KEY must be set in production")
    key_bytes = raw.encode("utf-8")
    if len(key_bytes) < 32:
        key_bytes = key_bytes.ljust(32, b"x")
    return Fernet(urlsafe_b64encode(key_bytes[:32]))


# ---------------------------------------------------------------------------
# Settings — priority: DB > env vars > defaults
# ---------------------------------------------------------------------------


def _get_db_settings() -> dict[str, Any] | None:
    """Read email_settings from the database singleton row. Returns None if
    the table doesn't exist or the row is not enabled."""
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT * FROM email_settings WHERE id = 1 AND enabled = TRUE"
                )
            ).fetchone()
    except Exception:
        return None

    if row is None:
        return None
    return dict(row._mapping)


def get_effective_email_config() -> dict[str, Any]:
    """Return the effective email configuration, resolved by priority:

    1. Database email_settings row (if enabled)
    2. Environment variables
    3. Development/test capture mode fallback
    """
    app_env = os.getenv("APP_ENV", "production")
    db = _get_db_settings()

    config: dict[str, Any] = {
        "delivery_mode": os.getenv("EMAIL_DELIVERY_MODE", "smtp"),
        "host": "",
        "port": 587,
        "security": "starttls",
        "username": "",
        "auth_secret": "",
        "from_email": "noreply@talentmatch.local",
        "from_name": "TalentMatch",
        "reply_to": "",
        "timeout": 15,
    }

    # Layer 2: env vars
    config["host"] = os.getenv("SMTP_HOST", "")
    config["port"] = int(os.getenv("SMTP_PORT", "587"))
    config["security"] = os.getenv("SMTP_SECURITY", "starttls")
    config["username"] = os.getenv("SMTP_USERNAME", "")
    config["auth_secret"] = os.getenv("SMTP_AUTH_SECRET", "")
    config["from_email"] = os.getenv("SMTP_FROM_EMAIL", config["from_email"])
    config["from_name"] = os.getenv("SMTP_FROM_NAME", config["from_name"])
    config["reply_to"] = os.getenv("SMTP_REPLY_TO", "")
    config["timeout"] = int(os.getenv("SMTP_TIMEOUT_SECONDS", "10"))
    config["delivery_mode"] = os.getenv("EMAIL_DELIVERY_MODE", "smtp")

    # Layer 1: DB overrides (including delivery_mode)
    if db:
        config["host"] = db.get("smtp_host") or config["host"]
        config["port"] = db.get("smtp_port") or config["port"]
        config["security"] = db.get("smtp_security") or config["security"]
        config["username"] = db.get("smtp_username") or config["username"]
        if db.get("smtp_auth_secret_encrypted"):
            try:
                f = _get_fernet()
                config["auth_secret"] = (
                    f.decrypt(
                        db["smtp_auth_secret_encrypted"].encode("utf-8")
                    ).decode("utf-8")
                )
            except Exception:
                logger.warning("Failed to decrypt DB auth secret, falling back to env")
        config["from_email"] = db.get("from_email") or config["from_email"]
        config["from_name"] = db.get("from_name") or config["from_name"]
        config["reply_to"] = db.get("reply_to") or config["reply_to"]
        config["timeout"] = db.get("timeout_seconds") or config["timeout"]
        # DB delivery_mode takes precedence over env var
        db_delivery_mode = db.get("delivery_mode")
        if db_delivery_mode:
            config["delivery_mode"] = db_delivery_mode

    # Production enforcement — only for actual SMTP connections
    if (
        app_env == "production"
        and config["delivery_mode"] == "smtp"
        and config["security"] == "none"
    ):
        raise RuntimeError("SMTP_SECURITY=none is forbidden in production")

    return config


# ---------------------------------------------------------------------------
# SMTP connection
# ---------------------------------------------------------------------------


def _try_smtp_connect(
    host: str, port: int, security: str, username: str, auth_secret: str, timeout: int,
) -> tuple[bool, str, smtplib.SMTP | None]:
    """Try a single SMTP connection strategy. Returns (ok, error_msg, conn)."""
    try:
        if security == "ssl":
            conn = smtplib.SMTP_SSL(host, port, timeout=timeout)
        else:
            conn = smtplib.SMTP(host, port, timeout=timeout)

        if security == "starttls":
            conn.starttls()

        if username and auth_secret:
            conn.login(username, auth_secret)

        return True, "", conn
    except smtplib.SMTPAuthenticationError:
        return False, "SMTP 认证失败（授权码或用户名错误）", None
    except smtplib.SMTPConnectError:
        return False, f"无法连接到 {host}:{port}", None
    except (socket.timeout, TimeoutError, OSError):
        # OSError catches Windows SSL handshake timeout (e.g. _ssl.c:993)
        return False, f"{host}:{port} 连接超时（可能是 SSL 握手卡住，将尝试备用策略）", None
    except ConnectionRefusedError:
        return False, f"{host}:{port} 连接被拒绝", None
    except socket.gaierror:
        return False, f"SMTP 服务器地址 {host} 无法解析", None
    except smtplib.SMTPNotSupportedError:
        return False, f"{host} 不支持 {security} 安全方式", None
    except Exception as exc:
        return False, f"{host}:{port} ({security}): {exc}", None


def _create_smtp_connection(config: dict[str, Any]) -> smtplib.SMTP:
    """Create and connect an SMTP client.  Tries multiple strategies when the
    first attempt fails.  Common fallback chain:

    1. Configured  host:port:security  (or auto-detected)
    2. Same host, alternate port+security (465↔587, ssl↔starttls)
    """
    host = config["host"]
    port = config["port"]
    security = config["security"]
    timeout = max(config["timeout"], 15)  # floor at 15 seconds
    username = config["username"]
    auth_secret = config["auth_secret"]

    if not host:
        raise ValueError("SMTP 服务器未配置")

    strategies: list[tuple[int, str, str]] = [
        # primary: what the user / auto-detect chose
        (port, security, "首选"),
    ]

    # Add fallback strategies (alternate port+security combo)
    alt_port = 587 if port == 465 else 465
    alt_security = "starttls" if security == "ssl" else "ssl"
    if (alt_port, alt_security) != (port, security):
        strategies.append((alt_port, alt_security, "备用"))

    errors: list[str] = []
    for try_port, try_sec, label in strategies:
        ok, err, conn = _try_smtp_connect(
            host, try_port, try_sec, username, auth_secret, timeout,
        )
        if ok and conn is not None:
            if label == "备用":
                logger.info(
                    "SMTP connected via fallback %s:%d (%s)", host, try_port, try_sec
                )
            return conn
        errors.append(f"[{label}] {err}")

    raise ValueError("; ".join(errors))


# ---------------------------------------------------------------------------
# Email template helpers
# ---------------------------------------------------------------------------

import html


def _escape(text: str) -> str:
    """HTML-escape a string."""
    return html.escape(text, quote=True)


def _render_verification_code_html(
    code: str, purpose: str, purpose_label: str
) -> str:
    """Render HTML verification code email."""
    return f"""\
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>TalentMatch — {_escape(purpose_label)}</title>
</head>
<body style="margin:0;padding:0;background:#131318;font-family:system-ui,-apple-system,sans-serif;">
<table width="100%%" cellpadding="0" cellspacing="0" style="background:#131318;padding:32px 16px;">
<tr><td align="center">
<table width="100%%" cellpadding="0" cellspacing="0"
  style="max-width:560px;background:#1f1f24;border-radius:12px;border:1px solid rgba(147,142,161,.15);">
  <!-- Header -->
  <tr>
    <td style="padding:32px 32px 0;text-align:center;">
      <span style="color:#cabeff;font-size:22px;font-weight:700;letter-spacing:-.5px;">◈ TalentMatch</span>
    </td>
  </tr>
  <!-- Body -->
  <tr>
    <td style="padding:24px 32px 32px;color:#e4e1e8;font-size:14px;line-height:1.7;">
      <p style="margin:0 0 16px;">您好，</p>
      <p style="margin:0 0 16px;">您请求的验证码用于<b>{_escape(purpose_label)}</b>。</p>
      <!-- Code box -->
      <table width="100%%" cellpadding="0" cellspacing="0" style="margin:24px 0;">
        <tr>
          <td align="center" style="padding:20px 16px;background:#2a2933;border-radius:8px;border:1px solid rgba(124,92,255,.2);">
            <span style="font-family:'JetBrains Mono',monospace;font-size:32px;font-weight:700;color:#cabeff;letter-spacing:8px;">{code}</span>
          </td>
        </tr>
      </table>
      <p style="margin:0 0 8px;color:#938ea1;font-size:13px;">• 验证码 <b>10 分钟内</b>有效</p>
      <p style="margin:0 0 8px;color:#938ea1;font-size:13px;">• 请勿将验证码转发或告知他人</p>
      <p style="margin:0 0 8px;color:#938ea1;font-size:13px;">• 若非本人操作，请忽略本邮件</p>
      {_render_purpose_note(purpose)}
    </td>
  </tr>
  <!-- Footer -->
  <tr>
    <td style="padding:16px 32px 24px;border-top:1px solid rgba(147,142,161,.08);text-align:center;color:#5c5770;font-size:11px;">
      <p style="margin:0 0 4px;">发送时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} (UTC+8)</p>
      <p style="margin:0;">此为系统自动发送邮件，请勿回复。</p>
    </td>
  </tr>
</table>
</td></tr>
</table>
</body>
</html>"""


def _render_purpose_note(purpose: str) -> str:
    """Render purpose-specific note."""
    if purpose == "password_reset":
        return (
            '<p style="margin:0 0 8px;color:#e4b85c;font-size:13px;">'
            "• 完成重置后，其他已登录的会话将失效</p>"
            '<p style="margin:0 0 8px;color:#e4b85c;font-size:13px;">'
            "• 若非本人操作，请勿使用验证码，并建议检查账号安全</p>"
        )
    return ""


def _render_verification_code_text(code: str, purpose: str, purpose_label: str) -> str:
    """Render plain-text verification code email."""
    lines = [
        "TalentMatch — 人岗智能匹配系统",
        "",
        f"您的验证码：{code}",
        "",
        f"此验证码用于{purpose_label}。",
        "验证码 10 分钟内有效，请勿转发或告知他人。",
        "若非本人操作，请忽略本邮件。",
    ]
    if purpose == "password_reset":
        lines.extend([
            "",
            "完成重置后，其他已登录的会话将失效。",
            "若非本人操作，请勿使用验证码，并建议检查账号安全。",
        ])
    lines.extend([
        "",
        f"发送时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "此为系统自动发送邮件，请勿回复。",
    ])
    return "\n".join(lines)


def _render_test_email_html(host: str, recipient: str) -> str:
    """Render HTML test email."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return f"""\
<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="utf-8"></head>
<body style="margin:0;padding:0;background:#131318;font-family:system-ui,sans-serif;">
<table width="100%%" cellpadding="0" cellspacing="0" style="background:#131318;padding:32px 16px;">
<tr><td align="center">
<table width="100%%" cellpadding="0" cellspacing="0"
  style="max-width:560px;background:#1f1f24;border-radius:12px;border:1px solid rgba(147,142,161,.15);">
  <tr>
    <td style="padding:32px;text-align:center;">
      <span style="color:#cabeff;font-size:22px;font-weight:700;">◈ TalentMatch</span>
    </td>
  </tr>
  <tr>
    <td style="padding:0 32px 24px;color:#e4e1e8;font-size:14px;line-height:1.7;">
      <p style="margin:0 0 12px;">✅ 邮件服务测试成功！</p>
      <p style="margin:0 0 8px;color:#938ea1;font-size:13px;">
        SMTP 主机：{_escape(host)}</p>
      <p style="margin:0 0 8px;color:#938ea1;font-size:13px;">
        发送时间：{now}</p>
      <p style="margin:0;color:#938ea1;font-size:13px;">
        这是一封管理员触发的测试邮件。</p>
    </td>
  </tr>
  <tr>
    <td style="padding:16px 32px 24px;border-top:1px solid rgba(147,142,161,.08);text-align:center;color:#5c5770;font-size:11px;">
      <p style="margin:0;">此为系统自动发送邮件，请勿回复。</p>
    </td>
  </tr>
</table>
</td></tr>
</table>
</body>
</html>"""


def _render_test_email_text(host: str) -> str:
    """Render plain-text test email."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return (
        "TalentMatch — 邮件服务测试成功\n"
        "\n"
        f"SMTP 主机：{host}\n"
        f"发送时间：{now}\n"
        "\n"
        "这是一封管理员触发的测试邮件。\n"
        "\n"
        "此为系统自动发送邮件，请勿回复。\n"
    )


# ---------------------------------------------------------------------------
# Sending functions
# ---------------------------------------------------------------------------


def _build_verification_code_message(
    config: dict[str, Any],
    recipient: str,
    code: str,
    purpose: str,
    purpose_label: str,
) -> EmailMessage:
    """Build a multipart verification code email."""
    msg = EmailMessage()
    subject_map = {
        "register": f"【TalentMatch】注册验证码：{code}",
        "password_reset": f"【TalentMatch】重置密码验证码：{code}",
    }
    msg["Subject"] = subject_map.get(purpose, f"【TalentMatch】验证码：{code}")
    msg["From"] = Address(config["from_name"], addr_spec=config["from_email"])
    msg["To"] = recipient
    if config["reply_to"]:
        msg["Reply-To"] = config["reply_to"]
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=config["from_email"].split("@")[-1])

    # Set both alternatives
    msg.set_content(
        _render_verification_code_text(code, purpose, purpose_label),
        charset="utf-8",
    )
    msg.add_alternative(
        _render_verification_code_html(code, purpose, purpose_label),
        subtype="html",
        charset="utf-8",
    )
    return msg


def _build_test_message(
    config: dict[str, Any],
    recipient: str,
) -> EmailMessage:
    """Build a multipart test email."""
    msg = EmailMessage()
    msg["Subject"] = "【TalentMatch】邮件服务测试成功"
    msg["From"] = Address(config["from_name"], addr_spec=config["from_email"])
    msg["To"] = recipient
    if config["reply_to"]:
        msg["Reply-To"] = config["reply_to"]
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=config["from_email"].split("@")[-1])

    msg.set_content(
        _render_test_email_text(config["host"]),
        charset="utf-8",
    )
    msg.add_alternative(
        _render_test_email_html(config["host"], recipient),
        subtype="html",
        charset="utf-8",
    )
    return msg


def send_verification_code_email(
    recipient: str,
    code: str,
    purpose: str,
) -> tuple[bool, str, str]:
    """Send a verification code email.

    Args:
        recipient: Target email address.
        code: The 6-digit verification code.
        purpose: 'register' or 'password_reset'.

    Returns:
        (success, message, delivery_mode)
    """
    purpose_label = "注册 TalentMatch 账号" if purpose == "register" else "重置 TalentMatch 密码"

    try:
        config = get_effective_email_config()
    except RuntimeError as e:
        return False, str(e), "error"

    delivery_mode = config["delivery_mode"]

    if delivery_mode == "capture":
        app_env = os.getenv("APP_ENV", "production")
        if app_env == "production":
            return False, "生产环境禁止使用 capture 模式", "error"
        logger.info(
            "CAPTURE mode — verification code for %s (%s): %s",
            recipient, purpose, code,
        )
        return True, "验证码已记录（capture 模式）", "capture"

    # SMTP send in a thread to avoid blocking the event loop
    result_holder: dict[str, Any] = {"success": False, "error": ""}

    def _send():
        try:
            config_snapshot = get_effective_email_config()
            msg = _build_verification_code_message(
                config_snapshot, recipient, code, purpose, purpose_label
            )
            conn = _create_smtp_connection(config_snapshot)
            try:
                conn.send_message(msg)
            finally:
                conn.quit()
            result_holder["success"] = True
        except ValueError as exc:
            result_holder["error"] = str(exc)
            logger.error("SMTP connection error: %s", exc)
        except smtplib.SMTPAuthenticationError:
            result_holder["error"] = "SMTP 认证失败，请检查用户名和授权码"
            logger.error("SMTP authentication failed")
        except smtplib.SMTPSenderRefused:
            result_holder["error"] = "发件邮箱被服务器拒绝，请确认发件邮箱与登录邮箱一致"
            logger.error("SMTP sender refused")
        except smtplib.SMTPRecipientsRefused:
            result_holder["error"] = "收件邮箱被服务器拒绝"
            logger.error("SMTP recipient refused")
        except Exception as exc:
            result_holder["error"] = f"邮件发送失败: {exc}"
            logger.error("SMTP send error: %s", exc)

    thread = threading.Thread(target=_send, daemon=True)
    thread.start()
    thread.join(timeout=config["timeout"] + 10)

    if thread.is_alive():
        return False, "邮件发送超时", "smtp"

    if result_holder["success"]:
        logger.info(
            "Verification email sent to %s (%s)", recipient, purpose
        )
        return True, "邮件已发送", "smtp"
    else:
        return False, result_holder.get("error", "邮件发送失败"), "smtp"


def send_test_email(recipient: str) -> tuple[bool, str, str]:
    """Send a test email to verify SMTP configuration.

    Returns (success, message, delivery_mode).
    """
    try:
        config = get_effective_email_config()
    except RuntimeError as e:
        return False, str(e), "error"

    delivery_mode = config["delivery_mode"]

    if delivery_mode == "capture":
        return True, "capture 模式 — 未实际发送邮件", "capture"

    result_holder: dict[str, Any] = {"success": False, "error": ""}
    connection_diag: list[str] = []

    def _send():
        nonlocal connection_diag
        try:
            config_snapshot = get_effective_email_config()
            msg = _build_test_message(config_snapshot, recipient)
            conn = _create_smtp_connection(config_snapshot)
            try:
                conn.send_message(msg)
            finally:
                conn.quit()
            result_holder["success"] = True
        except ValueError as exc:
            # _create_smtp_connection wraps all failures in ValueError
            # with detailed per-strategy diagnostics
            result_holder["error"] = str(exc)
            connection_diag.append(str(exc))
            logger.error("SMTP connection error: %s", exc)
        except smtplib.SMTPAuthenticationError:
            result_holder["error"] = "SMTP 认证失败，请检查用户名和授权码"
            logger.error("SMTP authentication failed")
        except smtplib.SMTPSenderRefused:
            result_holder["error"] = "发件邮箱被服务器拒绝，请确认发件邮箱与登录邮箱一致"
            logger.error("SMTP sender refused")
        except smtplib.SMTPRecipientsRefused:
            result_holder["error"] = "收件邮箱被服务器拒绝"
            logger.error("SMTP recipient refused")
        except Exception as exc:
            result_holder["error"] = f"邮件发送失败: {exc}"
            logger.error("SMTP test send error: %s", exc)

    thread = threading.Thread(target=_send, daemon=True)
    thread.start()
    thread.join(timeout=config["timeout"] + 10)

    if thread.is_alive():
        return False, "邮件发送超时（已尝试所有连接策略）", "smtp"

    if result_holder["success"]:
        logger.info("Test email sent to %s", recipient)
        return True, "测试邮件发送成功", "smtp"
    else:
        return False, result_holder.get("error", "邮件发送失败"), "smtp"


# ---------------------------------------------------------------------------
# Admin: get / update settings
# ---------------------------------------------------------------------------


def get_email_settings_for_admin() -> dict[str, Any]:
    """Return public-safe email settings for the admin panel.

    NEVER returns the raw auth secret — only configured/preview."""
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT * FROM email_settings WHERE id = 1")
            ).fetchone()
    except Exception:
        row = None

    config = get_effective_email_config()

    auth_secret_configured = bool(config.get("auth_secret"))
    auth_secret_stored = bool(row and row.smtp_auth_secret_encrypted)
    auth_secret_storage_error = auth_secret_stored and not auth_secret_configured
    auth_secret_preview = ""
    if auth_secret_configured and config.get("auth_secret"):
        s = config["auth_secret"]
        if len(s) > 4:
            auth_secret_preview = s[:2] + "****" + s[-2:]
        else:
            auth_secret_preview = "****"

    return {
        "enabled": bool(row.enabled) if row else False,
        "delivery_mode": config["delivery_mode"],
        "smtp_host": config["host"] or (row.smtp_host if row else ""),
        "smtp_port": config["port"] if config["host"] else (row.smtp_port if row else 587),
        "smtp_security": config["security"] or (row.smtp_security if row else "starttls"),
        "smtp_username": config["username"] or (row.smtp_username if row else ""),
        "auth_secret_configured": auth_secret_configured,
        "auth_secret_storage_error": auth_secret_storage_error,
        "auth_secret_preview": auth_secret_preview,
        "from_email": config["from_email"] or (row.from_email if row else ""),
        "from_name": config["from_name"] or (row.from_name if row else "TalentMatch"),
        "reply_to": config["reply_to"] or (row.reply_to if row else ""),
        "timeout_seconds": config["timeout"] if config["host"] else (row.timeout_seconds if row else 10),
        "updated_at": str(row.updated_at) if row and row.updated_at else None,
        "updated_by": row.updated_by if row else None,
    }


# ---------------------------------------------------------------------------
# SMTP auto-detection from email domain
# ---------------------------------------------------------------------------

_SMTP_PRESETS: dict[str, dict[str, str | int]] = {
    "qq.com":       {"host": "smtp.qq.com",       "port": 465, "security": "ssl"},
    "foxmail.com":  {"host": "smtp.qq.com",       "port": 465, "security": "ssl"},
    "163.com":      {"host": "smtp.163.com",      "port": 587, "security": "starttls"},
    "126.com":      {"host": "smtp.126.com",      "port": 465, "security": "ssl"},
    "yeah.net":     {"host": "smtp.yeah.net",     "port": 465, "security": "ssl"},
    "gmail.com":    {"host": "smtp.gmail.com",    "port": 465, "security": "ssl"},
    "outlook.com":  {"host": "smtp-mail.outlook.com", "port": 587, "security": "starttls"},
    "hotmail.com":  {"host": "smtp-mail.outlook.com", "port": 587, "security": "starttls"},
    "live.com":     {"host": "smtp-mail.outlook.com", "port": 587, "security": "starttls"},
    "aliyun.com":   {"host": "smtp.aliyun.com",   "port": 465, "security": "ssl"},
    "sina.com":     {"host": "smtp.sina.com",     "port": 465, "security": "ssl"},
    "sohu.com":     {"host": "smtp.sohu.com",     "port": 465, "security": "ssl"},
}


def _auto_detect_smtp(email: str) -> dict[str, str | int] | None:
    """Try to auto-detect SMTP settings from an email address domain.
    Returns None if the domain is not in the preset list."""
    if "@" not in email:
        return None
    domain = email.rsplit("@", 1)[-1].lower().strip()
    preset = _SMTP_PRESETS.get(domain)
    if preset is None:
        return None
    # Return a copy so callers can mutate
    return dict(preset)


def update_email_settings(
    updates: dict[str, Any],
    admin_name: str,
) -> dict[str, Any]:
    """Update email settings. Encrypts auth_secret if provided.

    SMTP host / port / security are auto-detected from the email domain
    when not explicitly provided — so the user only needs to fill in:
    from_email + auth_secret (授权码).

    Returns the updated public-safe settings.
    """
    with engine.connect() as conn:
        # Ensure singleton row exists
        conn.execute(
            text("INSERT IGNORE INTO email_settings (id, enabled) VALUES (1, FALSE)")
        )
        conn.commit()

        row = conn.execute(
            text("SELECT * FROM email_settings WHERE id = 1")
        ).fetchone()

        enabled = bool(updates.get("enabled", row.enabled if row else False))
        from_email = str(
            updates.get("from_email", row.from_email if row else "") or ""
        ).strip()

        # Auto-detect SMTP settings from email domain when fields are empty
        auto = _auto_detect_smtp(from_email) if from_email else None

        host = str(updates.get("smtp_host", row.smtp_host if row else "") or "").strip()
        if not host and auto:
            host = str(auto["host"])
            updates["smtp_host"] = host  # persist the auto-detected value

        port_val = updates.get("smtp_port")
        if port_val is None and row:
            port_val = row.smtp_port
        port = int(port_val or 587)
        if not updates.get("smtp_port") and auto:
            port = int(auto["port"])
            updates["smtp_port"] = port

        security = str(
            updates.get("smtp_security") or (row.smtp_security if row else "") or ""
        ).strip().lower()
        if (not security or security == "starttls") and auto:
            security = str(auto["security"])
            updates["smtp_security"] = security
        if not security:
            security = "starttls"

        # Auto-derive username from from_email when not provided
        username = str(
            updates.get("smtp_username", row.smtp_username if row else "") or ""
        ).strip()
        if not username and "@" in from_email:
            username = from_email
            updates["smtp_username"] = username

        new_secret = str(updates.get("auth_secret") or "")
        secret_usable = bool(new_secret)
        if not secret_usable and not updates.get("clear_auth_secret"):
            encrypted = row.smtp_auth_secret_encrypted if row else None
            if encrypted:
                try:
                    _get_fernet().decrypt(encrypted.encode("utf-8"))
                    secret_usable = True
                except Exception:
                    secret_usable = False

        # Resolve delivery_mode: updates > DB row > env var > default
        delivery_mode = str(
            updates.get("delivery_mode")
            or (row.delivery_mode if row else "")
            or os.getenv("EMAIL_DELIVERY_MODE", "smtp")
        ).strip().lower()
        if delivery_mode not in ("smtp", "capture"):
            raise ValueError("投递模式只能是 smtp 或 capture")
        # Reflect the resolved value so it gets persisted
        if "delivery_mode" not in updates:
            updates["delivery_mode"] = delivery_mode

        if port < 1 or port > 65535:
            raise ValueError("SMTP 端口必须在 1 到 65535 之间")
        if security not in ("ssl", "starttls"):
            raise ValueError("SMTP 安全方式只能是 SSL/TLS 或 STARTTLS")
        if enabled and delivery_mode == "smtp":
            # SMTP-specific validation — only enforced when actually sending via SMTP.
            # capture mode (personal-email workflow) skips these checks.
            if not host:
                raise ValueError("SMTP 服务器未配置")
            if "@" not in username:
                raise ValueError("SMTP 用户名必须填写完整邮箱地址")
            if (
                "@" not in from_email
                or from_email.lower().endswith(".local")
            ):
                raise ValueError("请填写真实可投递的发件邮箱")
            if not secret_usable:
                raise ValueError("邮箱授权码未配置或无法读取，请重新输入授权码")

        set_parts = []
        params: dict[str, Any] = {}

        field_map = {
            "enabled": ("enabled", lambda v: bool(v)),
            "delivery_mode": ("delivery_mode", str),
            "smtp_host": ("smtp_host", str),
            "smtp_port": ("smtp_port", int),
            "smtp_security": ("smtp_security", str),
            "smtp_username": ("smtp_username", str),
            "from_email": ("from_email", str),
            "from_name": ("from_name", str),
            "reply_to": ("reply_to", str),
            "timeout_seconds": ("timeout_seconds", int),
        }

        for api_key, (db_col, converter) in field_map.items():
            if api_key in updates and updates[api_key] is not None:
                set_parts.append(f"{db_col} = :{api_key}")
                params[api_key] = converter(updates[api_key])

        # Handle auth_secret separately (encrypt before storing)
        if updates.get("clear_auth_secret"):
            set_parts.append("smtp_auth_secret_encrypted = NULL")
        elif updates.get("auth_secret") is not None and updates["auth_secret"] != "":
            f = _get_fernet()
            encrypted = f.encrypt(
                updates["auth_secret"].encode("utf-8")
            ).decode("utf-8")
            set_parts.append("smtp_auth_secret_encrypted = :auth_secret_enc")
            params["auth_secret_enc"] = encrypted

        if set_parts:
            set_parts.append("updated_by = :updated_by")
            params["updated_by"] = admin_name
            sql = f"UPDATE email_settings SET {', '.join(set_parts)} WHERE id = 1"
            conn.execute(text(sql), params)
            conn.commit()
            logger.info("Email settings updated by %s", admin_name)

    return get_email_settings_for_admin()


# ---------------------------------------------------------------------------
# Audit logging
# ---------------------------------------------------------------------------


def write_audit_log(
    admin_id: int | None,
    admin_name: str | None,
    action: str,
    target_type: str | None = None,
    target_id: int | None = None,
    target_masked: str | None = None,
    result: str = "success",
    detail: str | None = None,
    ip_hash: str | None = None,
) -> None:
    """Write a security audit log entry.  Must NOT contain secrets/codes."""
    try:
        with engine.connect() as conn:
            conn.execute(
                text(
                    "INSERT INTO security_audit_log "
                    "(admin_id, admin_name, action, target_type, target_id, "
                    " target_masked, result, detail, ip_address_hash) "
                    "VALUES (:aid, :aname, :act, :ttype, :tid, :tm, :res, :det, :iph)"
                ),
                {
                    "aid": admin_id,
                    "aname": admin_name,
                    "act": action,
                    "ttype": target_type,
                    "tid": target_id,
                    "tm": target_masked,
                    "res": result,
                    "det": detail,
                    "iph": ip_hash,
                },
            )
            conn.commit()
    except Exception:
        logger.exception("Failed to write audit log")


# ---------------------------------------------------------------------------
# SMTP connectivity diagnostic
# ---------------------------------------------------------------------------


def diagnose_smtp() -> list[dict[str, Any]]:
    """Run step-by-step SMTP connectivity tests and return diagnostic results.

    Each entry: {"step": str, "ok": bool, "detail": str, "duration_ms": float}
    """
    import time as _time

    results: list[dict[str, Any]] = []
    config = get_effective_email_config()
    host = config["host"]
    port = config["port"]
    security = config["security"]
    username = config["username"]
    auth_secret = config["auth_secret"]
    timeout = max(config["timeout"], 10)

    if config["delivery_mode"] == "capture":
        return [{"step": "投递模式", "ok": True, "detail": "capture 模式，无需 SMTP 连接", "duration_ms": 0}]

    # Step 1: DNS resolve
    t0 = _time.monotonic()
    try:
        import socket as _socket
        ips = _socket.getaddrinfo(host, port, proto=_socket.IPPROTO_TCP)
        duration = round((_time.monotonic() - t0) * 1000, 1)
        results.append({"step": "DNS 解析", "ok": True, "detail": f"{host} -> {ips[0][4][0]}:{port}", "duration_ms": duration})
    except Exception as e:
        duration = round((_time.monotonic() - t0) * 1000, 1)
        results.append({"step": "DNS 解析", "ok": False, "detail": f"{host} 解析失败: {e}", "duration_ms": duration})
        return results

    # Step 2: TCP connect
    t0 = _time.monotonic()
    try:
        sock = _socket.create_connection((host, port), timeout=min(timeout, 10))
        sock.close()
        duration = round((_time.monotonic() - t0) * 1000, 1)
        results.append({"step": f"TCP 连接 {host}:{port}", "ok": True, "detail": f"端口 {port} 可达", "duration_ms": duration})
    except Exception as e:
        duration = round((_time.monotonic() - t0) * 1000, 1)
        results.append({"step": f"TCP 连接 {host}:{port}", "ok": False, "detail": f"无法连接: {e}", "duration_ms": duration})
        # Also try alternate port
        alt_port = 587 if port == 465 else 465
        t0b = _time.monotonic()
        try:
            sock2 = _socket.create_connection((host, alt_port), timeout=min(timeout, 10))
            sock2.close()
            duration_b = round((_time.monotonic() - t0b) * 1000, 1)
            results.append({"step": f"TCP 连接 {host}:{alt_port} (备用)", "ok": True, "detail": f"备用端口 {alt_port} 可达，建议切换端口", "duration_ms": duration_b})
        except Exception:
            duration_b = round((_time.monotonic() - t0b) * 1000, 1)
            results.append({"step": f"TCP 连接 {host}:{alt_port} (备用)", "ok": False, "detail": f"备用端口也失败 — 可能是网络防火墙阻止了出站 SMTP 连接", "duration_ms": duration_b})
        return results

    # Step 3: SMTP handshake (SSL or STARTTLS)
    t0 = _time.monotonic()
    try:
        ok, err, conn = _try_smtp_connect(host, port, security, "", "", timeout)
        if ok and conn:
            try:
                conn.quit()
            except Exception:
                pass
            duration = round((_time.monotonic() - t0) * 1000, 1)
            results.append({"step": f"SMTP {security.upper()} 握手", "ok": True, "detail": f"{host}:{port} ({security}) 握手成功", "duration_ms": duration})
        else:
            duration = round((_time.monotonic() - t0) * 1000, 1)
            results.append({"step": f"SMTP {security.upper()} 握手", "ok": False, "detail": err, "duration_ms": duration})
            # Try alternate security
            alt_security = "starttls" if security == "ssl" else "ssl"
            t0b = _time.monotonic()
            ok2, err2, conn2 = _try_smtp_connect(host, port, alt_security, "", "", timeout)
            if ok2 and conn2:
                try:
                    conn2.quit()
                except Exception:
                    pass
                duration_b = round((_time.monotonic() - t0b) * 1000, 1)
                results.append({"step": f"SMTP {alt_security.upper()} 握手 (备用)", "ok": True, "detail": f"建议将安全方式切换为 {alt_security}", "duration_ms": duration_b})
            else:
                duration_b = round((_time.monotonic() - t0b) * 1000, 1)
                results.append({"step": f"SMTP {alt_security.upper()} 握手 (备用)", "ok": False, "detail": err2, "duration_ms": duration_b})
            return results
    except Exception as e:
        duration = round((_time.monotonic() - t0) * 1000, 1)
        results.append({"step": f"SMTP {security.upper()} 握手", "ok": False, "detail": str(e), "duration_ms": duration})
        return results

    # Step 4: Login
    if not username or not auth_secret:
        results.append({"step": "SMTP 登录", "ok": False, "detail": "用户名或授权码为空", "duration_ms": 0})
        return results

    t0 = _time.monotonic()
    try:
        ok, err, conn = _try_smtp_connect(host, port, security, username, auth_secret, timeout)
        if ok and conn:
            try:
                conn.quit()
            except Exception:
                pass
            duration = round((_time.monotonic() - t0) * 1000, 1)
            results.append({"step": "SMTP 登录", "ok": True, "detail": "认证成功，邮件服务配置正确", "duration_ms": duration})
        else:
            duration = round((_time.monotonic() - t0) * 1000, 1)
            results.append({"step": "SMTP 登录", "ok": False, "detail": err, "duration_ms": duration})
    except Exception as e:
        duration = round((_time.monotonic() - t0) * 1000, 1)
        results.append({"step": "SMTP 登录", "ok": False, "detail": str(e), "duration_ms": duration})

    return results
