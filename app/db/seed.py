"""Account seeding — single source of truth for dev test accounts and
production-first-admin creation.

Idempotent by design: never overwrites or modifies existing accounts.

Environment control:

- ``APP_ENV``        — ``development`` | ``test`` | ``production`` (default)
- ``ENABLE_DEV_SEED`` — ``1`` to auto-create dev accounts (only honoured in dev/test)
- ``ADMIN_EMAIL``     — first admin email (any env)
- ``ADMIN_PASSWORD``  — first admin plain-text password (any env; hashed at startup)
"""

from __future__ import annotations

import logging

from sqlalchemy import text

from app.db.session import engine

logger = logging.getLogger(__name__)

# ======================================================================
# Dev / test accounts — only ever created when the users table is
# **completely empty** AND the environment explicitly allows it.
# ======================================================================

_DEV_ACCOUNTS = [
    {"email": "admin@talentmatch.cn",   "password": "admin123",   "name": "系统管理员", "role": "admin"},
    {"email": "hr_zhang@talentmatch.cn", "password": "hr123456",  "name": "张HR",       "role": "user"},
    {"email": "hr_li@talentmatch.cn",    "password": "hr123456",  "name": "李HR",       "role": "user"},
    {"email": "iv_wang@talentmatch.cn",  "password": "iv123456",  "name": "王面试官",    "role": "user"},
    {"email": "iv_chen@talentmatch.cn",  "password": "iv123456",  "name": "陈面试官",    "role": "user"},
]
# Smoke-test-only account — created on every dev/test start to ensure
# the startup smoke test never shares credentials with human accounts.
# The startup smoke test uses this account and logs out afterwards,
# so human admin/hr sessions are never invalidated.
_SMOKE_ACCOUNT = {
    "email": "smoke_runner@talentmatch.local",
    "password": "smoke_test_2026",
    "name": "烟测专用",
    "role": "user",
}

def _ensure_smoke_account() -> int:
    """Create or re-create the smoke-only test account.

    This account is idempotent: if it already exists, its password is
    reset to the known dev value so the startup smoke test always works.

    Only runs in development/test environments.
    Returns 1 if inserted, 2 if updated, 0 if skipped.
    """
    from app.core.security import hash_password, generate_session_id
    email = _SMOKE_ACCOUNT["email"]
    with engine.connect() as conn:
        existing = conn.execute(
            text("SELECT id, session_id FROM users WHERE email = :em"), {"em": email}
        ).fetchone()
        if existing:
            conn.execute(
                text("UPDATE users SET password_hash = :pw, is_active = 1, role = :rl WHERE id = :uid"),
                {"pw": hash_password(_SMOKE_ACCOUNT["password"]), "rl": "user", "uid": existing.id},
            )
            conn.commit()
            return 2
        else:
            conn.execute(
                text("INSERT INTO users (name, email, password_hash, role, is_active) VALUES (:nm, :em, :pw, :rl, 1)"),
                {"nm": _SMOKE_ACCOUNT["name"], "em": email, "pw": hash_password(_SMOKE_ACCOUNT["password"]), "rl": "user"},
            )
            conn.commit()
            return 1


def _users_count() -> int:
    """Return the number of rows in the users table."""
    with engine.connect() as conn:
        return conn.execute(text("SELECT COUNT(*) FROM users")).scalar() or 0


def _insert_user(name: str, email: str, password: str, role: str) -> None:
    """Insert a single user with a bcrypt-hashed password."""
    from app.core.security import hash_password

    hashed = hash_password(password)
    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO users (name, email, password_hash, role, is_active) "
                "VALUES (:nm, :em, :pw, :rl, 1)"
            ),
            {"nm": name, "em": email, "pw": hashed, "rl": role},
        )
        conn.commit()


# ======================================================================
# Public API
# ======================================================================

def seed_dev_accounts(app_env: str, enable_dev_seed: bool) -> int:
    """Create the 5 built-in dev/test accounts **only when ALL conditions hold**:

    1. ``app_env`` is ``development`` or ``test``
    2. ``enable_dev_seed`` is ``True`` (``ENABLE_DEV_SEED=1``)
    3. The ``users`` table is completely empty

    The smoke runner account is always created/updated in dev/test mode
    regardless of whether the users table is populated — it is idempotent
    and never affects existing real accounts.

    Returns the number of accounts created.

    Never overwrites or modifies existing rows (except smoke account
    password reset — that account is dedicated to automated testing).
    """
    if app_env not in ("development", "test"):
        logger.info(
            "APP_ENV=%s — dev seed skipped (only runs in development/test)",
            app_env,
        )
        return 0

    if not enable_dev_seed:
        logger.info(
            "ENABLE_DEV_SEED is not set — dev seed skipped. "
            "Set ENABLE_DEV_SEED=1 to auto-create test accounts on first start.",
        )
        return 0

    created = 0

    count = _users_count()
    if count == 0:
        logger.info("Users table is empty — seeding %d dev accounts …", len(_DEV_ACCOUNTS))
        for acct in _DEV_ACCOUNTS:
            _insert_user(acct["name"], acct["email"], acct["password"], acct["role"])
        created += len(_DEV_ACCOUNTS)
        logger.info("Seeded %d dev accounts successfully", len(_DEV_ACCOUNTS))
    else:
        logger.info("Users table already has %d row(s) — skipping dev seed", count)

    # Smoke runner account — always ensure it exists in dev/test, even when
    # the users table already has data.  Idempotent: inserts if missing,
    # resets password to known value if present.  Never touches real accounts.
    smoke_result = _ensure_smoke_account()
    if smoke_result == 1:
        created += 1
    logger.info("Smoke account: %s", "created" if smoke_result == 1 else ("updated" if smoke_result == 2 else "skipped"))
    return created


def create_admin_from_env(admin_email: str | None, admin_password: str | None) -> int:
    """Create the first admin account from environment variables.

    Only acts when:
    - BOTH ``admin_email`` and ``admin_password`` are non-empty
    - The ``users`` table is completely empty (first-run only)

    Returns 1 if an admin was created, 0 otherwise.
    Never overwrites or modifies existing rows.
    """
    if not admin_email or not admin_password:
        return 0

    count = _users_count()
    if count > 0:
        logger.info(
            "Users table already has %d row(s) — skipping admin-from-env creation",
            count,
        )
        return 0

    logger.info("Creating initial admin account from ADMIN_EMAIL / ADMIN_PASSWORD")
    _insert_user("管理员", admin_email.strip().lower(), admin_password, "admin")
    logger.info("Initial admin account created")
    return 1
