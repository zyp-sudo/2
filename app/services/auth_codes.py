"""Email verification code service.

Generates cryptographically secure 6-digit codes, stores HMAC-SHA256
digests + Fernet-encrypted ciphertext, enforces rate limits and lifecycle
(expiry, supersede, max attempts), and provides transactional consume.

Security properties:
- Codes are NOT stored in plaintext in the database.
- Verification uses constant-time HMAC comparison with a server-side pepper.
- Ciphertext is stored separately (Fernet) for admin reveal — NOT used in
  the normal verification path.
- Rate limits are enforced via the database (survives restarts).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time
from base64 import urlsafe_b64encode
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet
from sqlalchemy import text

from app.db.session import engine

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_CODE_LENGTH = 6
_CODE_CHARS = "0123456789"

_CIPHERTEXT_RETENTION_HOURS = 24  # keep ciphertext for admin reveal
_METADATA_RETENTION_DAYS = 30     # keep audit metadata

# ---------------------------------------------------------------------------
# Pepper & encryption key helpers
# ---------------------------------------------------------------------------


def _get_pepper() -> str:
    """Return the email code pepper from env or a dev default (loud warning)."""
    pepper = os.getenv("EMAIL_CODE_PEPPER", "")
    if not pepper:
        app_env = os.getenv("APP_ENV", "production")
        if app_env in ("development", "test"):
            pepper = "xh202621-email-code-pepper-dev-only"
            logger.warning(
                "EMAIL_CODE_PEPPER not set — using INSECURE dev default. "
                "Set EMAIL_CODE_PEPPER in production!"
            )
        else:
            raise RuntimeError(
                "EMAIL_CODE_PEPPER must be set in production"
            )
    return pepper


def _get_encryption_key() -> bytes:
    """Return a 32-byte Fernet key derived from AUTH_ENCRYPTION_KEY or env."""
    raw = os.getenv("AUTH_ENCRYPTION_KEY", "")
    if not raw:
        app_env = os.getenv("APP_ENV", "production")
        if app_env in ("development", "test"):
            raw = "xh202621-auth-encryption-dev-key-change-in-production!!"
            logger.warning(
                "AUTH_ENCRYPTION_KEY not set — using INSECURE dev default."
            )
        else:
            raise RuntimeError(
                "AUTH_ENCRYPTION_KEY must be set in production"
            )
    # Fernet requires a 32-byte urlsafe-base64-encoded key
    key_bytes = raw.encode("utf-8")
    if len(key_bytes) < 32:
        key_bytes = key_bytes.ljust(32, b"x")
    return urlsafe_b64encode(key_bytes[:32])


def _get_fernet() -> Fernet:
    """Return a Fernet instance for the current encryption key."""
    return Fernet(_get_encryption_key())


# ---------------------------------------------------------------------------
# Code generation
# ---------------------------------------------------------------------------


def generate_code() -> str:
    """Generate a cryptographically secure 6-digit numeric code (zero-padded)."""
    code = "".join(secrets.choice(_CODE_CHARS) for _ in range(_CODE_LENGTH))
    return code


def _hash_code(code: str) -> str:
    """HMAC-SHA256 the code with the server-side pepper."""
    pepper = _get_pepper()
    return hmac.new(
        pepper.encode("utf-8"),
        code.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _verify_code_hash(code: str, code_hash: str) -> bool:
    """Constant-time comparison of code's HMAC against stored hash."""
    expected = _hash_code(code)
    return hmac.compare_digest(expected, code_hash)


def _encrypt_code(code: str) -> str:
    """Fernet-encrypt the plaintext code for admin reveal."""
    f = _get_fernet()
    return f.encrypt(code.encode("utf-8")).decode("utf-8")


def _decrypt_code(ciphertext: str) -> str | None:
    """Decrypt a Fernet ciphertext back to plaintext code. Returns None on failure."""
    try:
        f = _get_fernet()
        return f.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except Exception:
        logger.warning("Failed to decrypt verification code ciphertext")
        return None


# ---------------------------------------------------------------------------
# IP hashing (one-way, with pepper — not reversible)
# ---------------------------------------------------------------------------


def hash_ip(ip: str) -> str:
    """One-way HMAC hash of client IP for audit/rate-limiting."""
    pepper = _get_pepper()
    return hmac.new(
        pepper.encode("utf-8"),
        ip.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def mask_ip(ip_hash: str | None) -> str | None:
    """Return a masked version of an IP hash for display."""
    if not ip_hash:
        return None
    return ip_hash[:4] + "****" + ip_hash[-4:] if len(ip_hash) > 8 else "****"


def mask_email(email: str) -> str:
    """Return a partially masked email for display, e.g. 'us***@example.com'."""
    if "@" not in email:
        return email[:2] + "***"
    local, domain = email.rsplit("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "***"
    else:
        masked_local = local[:2] + "***" + local[-1]
    return f"{masked_local}@{domain}"


# ---------------------------------------------------------------------------
# Rate limit checks (database-backed)
# ---------------------------------------------------------------------------


def _get_ttl() -> int:
    return int(os.getenv("EMAIL_CODE_TTL_SECONDS", "600"))


def _get_resend_seconds() -> int:
    return int(os.getenv("EMAIL_CODE_RESEND_SECONDS", "60"))


def _get_max_attempts() -> int:
    return int(os.getenv("EMAIL_CODE_MAX_ATTEMPTS", "5"))


def check_resend_cooldown(email: str, purpose: str) -> int | None:
    """Return seconds until next resend is allowed, or None if allowed now."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT MAX(created_at) AS last_sent "
                "FROM auth_email_codes "
                "WHERE email = :em AND purpose = :purp AND status = 'sent'"
            ),
            {"em": email, "purp": purpose},
        ).fetchone()

    if row and row.last_sent:
        elapsed = (datetime.now() - row.last_sent).total_seconds()
        cooldown = _get_resend_seconds()
        if elapsed < cooldown:
            return int(cooldown - elapsed)
    return None


def check_email_hourly_limit(email: str) -> int | None:
    """Return count of codes sent to this email in the last hour, or None if check fails."""
    with engine.connect() as conn:
        count = conn.execute(
            text(
                "SELECT COUNT(*) FROM auth_email_codes "
                "WHERE email = :em AND created_at > :since"
            ),
            {
                "em": email,
                "since": datetime.now() - timedelta(hours=1),
            },
        ).scalar()
    return count


def check_ip_hourly_limit(ip_hash: str) -> int | None:
    """Return count of codes requested from this IP in the last hour."""
    with engine.connect() as conn:
        count = conn.execute(
            text(
                "SELECT COUNT(*) FROM auth_email_codes "
                "WHERE requested_ip_hash = :iph AND created_at > :since"
            ),
            {
                "iph": ip_hash,
                "since": datetime.now() - timedelta(hours=1),
            },
        ).scalar()
    return count


# ---------------------------------------------------------------------------
# Code lifecycle
# ---------------------------------------------------------------------------


def create_code(
    email: str,
    purpose: str,
    ip_hash: str,
) -> tuple[str, int]:
    """Create a new verification code record.

    Returns (plaintext_code, record_id).  The code is generated, hashed,
    encrypted, and stored.  Any previous pending/sent codes for the same
    email+purpose are marked as superseded.

    Does NOT set status to 'sent' — that's done by the email service after
    successful delivery.
    """
    code = generate_code()
    code_hash = _hash_code(code)
    ciphertext = _encrypt_code(code)
    ttl = _get_ttl()
    max_attempts = _get_max_attempts()
    expires_at = datetime.now() + timedelta(seconds=ttl)

    with engine.connect() as conn:
        # Supersede old codes for same email + purpose
        conn.execute(
            text(
                "UPDATE auth_email_codes SET status = 'superseded' "
                "WHERE email = :em AND purpose = :purp AND status IN ('pending', 'sent')"
            ),
            {"em": email, "purp": purpose},
        )

        # Insert new code
        result = conn.execute(
            text(
                "INSERT INTO auth_email_codes "
                "(email, purpose, code_hash, code_ciphertext, status, "
                " max_attempts, requested_ip_hash, expires_at) "
                "VALUES (:em, :purp, :ch, :cc, 'pending', :ma, :iph, :exp)"
            ),
            {
                "em": email,
                "purp": purpose,
                "ch": code_hash,
                "cc": ciphertext,
                "ma": max_attempts,
                "iph": ip_hash,
                "exp": expires_at,
            },
        )
        conn.commit()
        record_id = result.lastrowid

    logger.info(
        "Verification code created: id=%s email=%s purpose=%s",
        record_id,
        mask_email(email),
        purpose,
    )
    return code, record_id


def mark_sent(record_id: int) -> None:
    """Mark a code record as successfully sent."""
    with engine.connect() as conn:
        conn.execute(
            text(
                "UPDATE auth_email_codes SET status = 'sent', sent_at = NOW() "
                "WHERE id = :rid AND status = 'pending'"
            ),
            {"rid": record_id},
        )
        conn.commit()


def mark_send_failed(record_id: int) -> None:
    """Mark a code record as send_failed."""
    with engine.connect() as conn:
        conn.execute(
            text(
                "UPDATE auth_email_codes SET status = 'send_failed' "
                "WHERE id = :rid"
            ),
            {"rid": record_id},
        )
        conn.commit()


def verify_and_consume(
    email: str,
    purpose: str,
    code: str,
    conn=None,
) -> tuple[bool, str, int | None]:
    """Verify a code and mark it as consumed in a transaction.

    Args:
        email: Normalized email.
        purpose: 'register' or 'password_reset'.
        code: The plaintext code to verify.
        conn: Optional existing DB connection (for transaction wrapping).

    Returns:
        (success, message, record_id)
        - success: True if verified and consumed.
        - message: User-facing message (on failure).
        - record_id: The matching record ID if success, else None.
    """
    own_conn = conn is None
    if own_conn:
        conn = engine.connect()

    try:
        trans = conn.begin() if own_conn else None

        # Lock the latest valid code for this email+purpose
        row = conn.execute(
            text(
                "SELECT id, code_hash, code_ciphertext, status, attempt_count, "
                "max_attempts, expires_at "
                "FROM auth_email_codes "
                "WHERE email = :em AND purpose = :purp "
                "  AND status IN ('pending', 'sent') "
                "ORDER BY created_at DESC "
                "LIMIT 1 "
                "FOR UPDATE"
            ),
            {"em": email, "purp": purpose},
        ).fetchone()

        if row is None:
            if trans:
                trans.rollback()
            return False, "验证码无效或已过期", None

        # Check expiry (lazy update to expired)
        if row.expires_at and row.expires_at < datetime.now():
            conn.execute(
                text(
                    "UPDATE auth_email_codes SET status = 'expired' WHERE id = :rid"
                ),
                {"rid": row.id},
            )
            if trans:
                trans.commit()
            return False, "验证码已过期，请重新获取", None

        # Check attempt limit
        if row.attempt_count >= row.max_attempts:
            conn.execute(
                text(
                    "UPDATE auth_email_codes SET status = 'expired' WHERE id = :rid"
                ),
                {"rid": row.id},
            )
            if trans:
                trans.commit()
            return False, "验证码尝试次数过多，已失效，请重新获取", None

        # Constant-time code verification
        if not _verify_code_hash(code, row.code_hash):
            # Increment attempt count
            conn.execute(
                text(
                    "UPDATE auth_email_codes SET attempt_count = attempt_count + 1, "
                    "last_attempt_at = NOW() WHERE id = :rid"
                ),
                {"rid": row.id},
            )
            if trans:
                trans.commit()
            remaining = row.max_attempts - row.attempt_count - 1
            if remaining <= 0:
                return False, "验证码尝试次数过多，已失效，请重新获取", None
            return False, f"验证码错误，还剩 {remaining} 次尝试机会", None

        # Success — consume the code
        conn.execute(
            text(
                "UPDATE auth_email_codes SET status = 'consumed', "
                "consumed_at = NOW(), attempt_count = attempt_count + 1 "
                "WHERE id = :rid"
            ),
            {"rid": row.id},
        )

        if trans:
            trans.commit()

        logger.info(
            "Verification code consumed: id=%s email=%s purpose=%s",
            row.id,
            mask_email(email),
            purpose,
        )
        return True, "验证成功", row.id

    except Exception:
        if own_conn and conn:
            try:
                if trans:
                    trans.rollback()
            except Exception:
                pass
        raise
    finally:
        if own_conn and conn:
            conn.close()


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------


def cleanup_expired_codes() -> dict:
    """Idempotent cleanup:
    - Clear ciphertext from consumed/expired records older than 24h.
    - Delete metadata records older than 30 days.
    - Mark expired records that are past their expires_at.
    """
    result = {"ciphertext_cleared": 0, "metadata_deleted": 0, "expired_marked": 0}

    with engine.connect() as conn:
        # Mark truly expired as 'expired'
        r = conn.execute(
            text(
                "UPDATE auth_email_codes SET status = 'expired' "
                "WHERE status IN ('pending', 'sent') AND expires_at < NOW()"
            )
        )
        result["expired_marked"] = r.rowcount

        # Clear ciphertext from consumed/expired after retention
        r = conn.execute(
            text(
                "UPDATE auth_email_codes SET code_ciphertext = NULL "
                "WHERE status IN ('consumed', 'expired', 'superseded', 'send_failed') "
                "  AND code_ciphertext IS NOT NULL "
                "  AND updated_at < NOW() - INTERVAL :hrs HOUR"
            ),
            {"hrs": _CIPHERTEXT_RETENTION_HOURS},
        )
        result["ciphertext_cleared"] = r.rowcount

        # Delete old metadata
        r = conn.execute(
            text(
                "DELETE FROM auth_email_codes "
                "WHERE status IN ('consumed', 'expired', 'superseded', 'send_failed') "
                "  AND created_at < NOW() - INTERVAL :days DAY"
            ),
            {"days": _METADATA_RETENTION_DAYS},
        )
        result["metadata_deleted"] = r.rowcount

        conn.commit()

    if any(result.values()):
        logger.info("Verification code cleanup: %s", result)
    return result


def can_reveal_code(record_id: int) -> bool:
    """Check if a code record still has decryptable ciphertext."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT code_ciphertext FROM auth_email_codes WHERE id = :rid"
            ),
            {"rid": record_id},
        ).fetchone()
    return row is not None and row.code_ciphertext is not None


def reveal_code(record_id: int) -> tuple[str | None, int, str]:
    """Decrypt and return the plaintext code for admin viewing.

    Returns (code, expires_in_seconds, message).
    - code is None if cannot reveal.
    - expires_in_seconds is seconds until the code expires (0 if expired).
    """
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT code_ciphertext, expires_at, status "
                "FROM auth_email_codes WHERE id = :rid"
            ),
            {"rid": record_id},
        ).fetchone()

    if row is None:
        return None, 0, "记录不存在"

    if not row.code_ciphertext:
        return None, 0, "验证码密文已清理，无法查看"

    code = _decrypt_code(row.code_ciphertext)
    if code is None:
        return None, 0, "验证码解密失败"

    # Calculate remaining time
    if row.expires_at:
        remaining = max(
            0,
            int(
                (
                    row.expires_at.replace(tzinfo=None)
                    - datetime.now()
                ).total_seconds()
            ),
        )
    else:
        remaining = 0

    if row.status == "expired" or remaining <= 0:
        return code, 0, "验证码已过期"

    return code, remaining, "ok"
