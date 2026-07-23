"""Authentication routes — login, logout, current-user, seed accounts.

Single-session enforcement (互斥登入):
- Every successful login generates a new session_id stored in the users table.
- The JWT carries that session_id.
- ``get_current_user`` verifies the JWT session_id against the DB on EVERY request.
- So when the same account logs in from a second device, the first device's
  session_id becomes stale → its next request gets 401 "会话已失效".
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import text

from app.core.security import (
    AUTH_COOKIE_NAME,
    AUTH_COOKIE_MAX_AGE,
    create_access_token,
    generate_session_id,
    get_current_user,
    verify_password,
)
from app.db.session import engine

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# ====================================================================
# POST /api/auth/login
# ====================================================================

@router.post("/login")
def login(body: dict, response: Response) -> dict:
    """Authenticate with email + password.

    Returns a JWT token and sets an HttpOnly cookie for browser navigation.
    Calling this **invalidates any previous session** for the same account (互斥登入).
    """
    email = (body.get("email") or "").strip().lower()
    password = body.get("password") or ""

    if not email or not password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="邮箱和密码不能为空",
        )

    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT id, name, password_hash, role, is_active "
                "FROM users WHERE email = :email LIMIT 1"
            ),
            {"email": email},
        ).fetchone()

    if row is None:
        logger.info("Login attempt for unknown email: %s", email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误",
        )

    if not row.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账户已被禁用，请联系管理员",
        )

    if not verify_password(password, row.password_hash):
        logger.info("Wrong password for user %s (%s)", row.id, email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码错误",
        )

    # ---- Generate new session — this invalidates any old session ----
    session_id = generate_session_id()
    token = create_access_token(user_id=row.id, role=row.role, session_id=session_id)

    with engine.connect() as conn:
        conn.execute(
            text("UPDATE users SET session_id = :sid WHERE id = :uid"),
            {"sid": session_id, "uid": row.id},
        )
        conn.commit()

    logger.info("User %s (%s) logged in, new session issued", row.id, email)

    # Set HttpOnly cookie so browser navigation to admin pages works
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=AUTH_COOKIE_MAX_AGE,
        httponly=True,
        secure=False,  # True in production with HTTPS
        samesite="strict",
        path="/",
    )

    return {
        "token": token,
        "user": {
            "id": row.id,
            "name": row.name,
            "email": email,
            "role": row.role,
        },
    }


# ====================================================================
# GET /api/auth/me
# ====================================================================

@router.get("/me")
def me(user: dict = Depends(get_current_user)) -> dict:
    """Return the currently logged-in user's profile."""
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT id, name, email, phone, city, role, is_active, "
                "target_position, target_city, created_at "
                "FROM users WHERE id = :uid LIMIT 1"
            ),
            {"uid": user["user_id"]},
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")

    return {
        "id": row.id,
        "name": row.name,
        "email": row.email,
        "phone": row.phone,
        "city": row.city,
        "role": row.role,
        "is_active": row.is_active,
        "target_position": row.target_position,
        "target_city": row.target_city,
        "created_at": str(row.created_at) if row.created_at else None,
    }


# ====================================================================
# POST /api/auth/logout
# ====================================================================

@router.post("/logout")
def logout(user: dict = Depends(get_current_user), response: Response = None) -> dict:
    """Clear the current session — logs out from ALL devices for this account."""
    with engine.connect() as conn:
        conn.execute(
            text("UPDATE users SET session_id = NULL WHERE id = :uid"),
            {"uid": user["user_id"]},
        )
        conn.commit()
    logger.info("User %s logged out, session cleared", user["user_id"])
    if response:
        response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"message": "已登出"}
