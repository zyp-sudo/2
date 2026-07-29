"""Authentication routes — login, logout, current-user, registration,
forgot/reset password, seed accounts.

Single-session enforcement (互斥登入):
- Every successful login generates a new session_id stored in the users table.
- The JWT carries that session_id.
- ``get_current_user`` verifies the JWT session_id against the DB on EVERY request.
- So when the same account logs in from a second device, the first device's
  session_id becomes stale → its next request gets 401 "会话已失效".
"""

from __future__ import annotations

import logging
import os
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import text

from app.core.security import (
    AUTH_COOKIE_NAME,
    AUTH_COOKIE_MAX_AGE,
    create_access_token,
    generate_session_id,
    get_current_user,
    get_current_user_header_or_cookie,
    hash_password,
    verify_password,
)
from app.db.session import engine
from app.schemas.auth import (
    ForgotPasswordSendCodeRequest,
    ForgotPasswordSendCodeResponse,
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    RegisterSendCodeRequest,
    RegisterUserInfo,
    ResetPasswordRequest,
    ResetPasswordResponse,
    SendCodeResponse,
    validate_password_strength,
)
from app.services.auth_codes import (
    check_email_hourly_limit,
    check_ip_hourly_limit,
    check_resend_cooldown,
    create_code,
    hash_ip,
    mark_send_failed,
    mark_sent,
    mask_email,
    verify_and_consume,
)
from app.services.email_service import send_verification_code_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_client_ip(request: Request) -> str:
    """Extract client IP from trusted proxy headers or direct connection."""
    # Trust standard proxy headers when behind a known reverse proxy
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    real_ip = request.headers.get("X-Real-IP", "")
    if real_ip:
        return real_ip.strip()
    if request.client:
        return request.client.host or "127.0.0.1"
    return "127.0.0.1"


def _is_https(request: Request) -> bool:
    """Determine if the request came over HTTPS."""
    # Trust the X-Forwarded-Proto header from a reverse proxy
    proto = request.headers.get("X-Forwarded-Proto", "")
    if proto.lower() == "https":
        return True
    url = str(request.url)
    return url.startswith("https://")


# ====================================================================
# POST /api/auth/login
# ====================================================================


@router.post("/login")
def login(body: dict, request: Request, response: Response) -> dict:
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

    # Use consistent timing to prevent user enumeration via timing
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT id, name, password_hash, role, is_active "
                "FROM users WHERE email = :email LIMIT 1"
            ),
            {"email": email},
        ).fetchone()

    # Anti-enumeration: for unknown emails, still run bcrypt to avoid timing leak
    _DUMMY_HASH = "$2b$12$LJ3m4ys3GZfnYMz8kVsKaOSN5dRfh6lKR4OjYKuFv4Oy1F5hBXBWa"

    if row is None:
        # Unknown email — run dummy password check for timing consistency
        verify_password(password, _DUMMY_HASH)
        logger.info("Login attempt for unknown email")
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
        logger.info("Wrong password for user %s", row.id)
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

    logger.info("User %s logged in, new session issued", row.id)

    # Set HttpOnly cookie
    secure = _is_https(request)
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=AUTH_COOKIE_MAX_AGE,
        httponly=True,
        secure=secure,
        samesite="strict",
        path="/",
        domain=None,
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
def me(user: dict = Depends(get_current_user_header_or_cookie)) -> dict:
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
# GET /api/auth/members
# ====================================================================

@router.get("/members")
def members(user: dict = Depends(get_current_user_header_or_cookie)) -> dict:
    """Return active registered accounts that can be assigned recruitment work.

    Only the minimum profile needed by assignment controls is exposed. Password,
    session and personal profile fields are intentionally excluded.
    """
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT id, name, email, role "
                "FROM users WHERE is_active = TRUE "
                "ORDER BY CASE WHEN id = :current_id THEN 0 ELSE 1 END, "
                "name ASC, id ASC"
            ),
            {"current_id": user["user_id"]},
        ).fetchall()

    return {
        "items": [
            {
                "id": row.id,
                "name": row.name,
                "email": row.email,
                "role": row.role,
            }
            for row in rows
        ]
    }


# ====================================================================
# POST /api/auth/logout
# ====================================================================

@router.post("/logout")
def logout(
    user: dict = Depends(get_current_user_header_or_cookie),
    request: Request = None,
    response: Response = None,
) -> dict:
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


# ====================================================================
# POST /api/auth/register/send-code
# ====================================================================

@router.post("/register/send-code", status_code=200)
def register_send_code(
    body: RegisterSendCodeRequest,
    request: Request,
) -> SendCodeResponse:
    """Send a registration verification code to the given email.

    Returns 409 if the email is already registered.
    """
    from app.core.config import get_settings

    settings = get_settings()
    email = body.email
    ip = _get_client_ip(request)
    ip_hash = hash_ip(ip)

    # Check if email already registered
    with engine.connect() as conn:
        existing = conn.execute(
            text("SELECT id FROM users WHERE email = :em LIMIT 1"),
            {"em": email},
        ).fetchone()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该邮箱已注册，请直接登录",
        )

    # Rate limit: resend cooldown
    cooldown = check_resend_cooldown(email, "register")
    if cooldown is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"验证码已发送，请 {cooldown} 秒后再试",
            headers={"Retry-After": str(cooldown)},
        )

    # Rate limit: hourly per email (max 5)
    email_hourly = check_email_hourly_limit(email)
    if email_hourly and email_hourly >= 5:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="该邮箱请求过于频繁，请稍后再试",
            headers={"Retry-After": "3600"},
        )

    # Rate limit: hourly per IP (max 30)
    ip_hourly = check_ip_hourly_limit(ip_hash)
    if ip_hourly and ip_hourly >= 30:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="请求过于频繁，请稍后再试",
            headers={"Retry-After": "3600"},
        )

    # Create code
    code, record_id = create_code(email, "register", ip_hash)

    # Send email
    success, msg, delivery_mode = send_verification_code_email(
        email, code, "register"
    )

    if success:
        mark_sent(record_id)
    else:
        mark_send_failed(record_id)
        if delivery_mode == "error":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="邮件服务未配置，请联系管理员",
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"验证码发送失败: {msg}",
            )

    return SendCodeResponse(
        message="验证码已发送，请检查邮箱",
        expires_in=settings.email_code_ttl_seconds,
        resend_after=settings.email_code_resend_seconds,
    )


# ====================================================================
# POST /api/auth/register
# ====================================================================

@router.post("/register", status_code=201)
def register(body: RegisterRequest) -> RegisterResponse:
    """Complete registration with email verification code.

    Creates a new user with role='user' in a transaction with code consumption.
    """
    name = body.name
    email = body.email
    password = body.password
    code = body.code

    # Verify and consume code in a transaction with user creation
    user_id = None
    with engine.connect() as conn:
        trans = conn.begin()

        try:
            # Verify and consume the code
            ok, msg, code_id = verify_and_consume(email, "register", code, conn=conn)
            if not ok:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=msg,
                )

            # Create user — role is always 'user', hardcoded server-side
            hashed = hash_password(password)
            result = conn.execute(
                text(
                    "INSERT INTO users (name, email, password_hash, role, is_active, "
                    "email_verified_at) "
                    "VALUES (:nm, :em, :pw, 'user', TRUE, NOW())"
                ),
                {"nm": name, "em": email, "pw": hashed},
            )
            user_id = result.lastrowid
            trans.commit()

        except HTTPException:
            trans.rollback()
            raise
        except Exception as e:
            trans.rollback()
            # Check for duplicate email (unique constraint violation)
            err_str = str(e).lower()
            if "duplicate" in err_str or "unique" in err_str or "1062" in err_str:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="该邮箱已注册，请直接登录",
                )
            logger.exception("Failed to create user during registration")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="注册失败，请稍后重试",
            )

    logger.info(
        "New user registered: id=%s email=%s", user_id, mask_email(email)
    )

    return RegisterResponse(
        message="注册成功，请登录",
        user=RegisterUserInfo(
            id=user_id,
            name=name,
            email=email,
            role="user",
        ),
    )


# ====================================================================
# POST /api/auth/password/forgot/send-code
# ====================================================================

@router.post("/password/forgot/send-code")
def forgot_password_send_code(
    body: ForgotPasswordSendCodeRequest,
    request: Request,
) -> ForgotPasswordSendCodeResponse:
    """Send a password-reset verification code.

    IMPORTANT: Does NOT reveal whether the email is registered.
    Always returns the same public response regardless of email existence.
    Rate limits still apply to prevent abuse.
    """
    email = body.email
    ip = _get_client_ip(request)
    ip_hash = hash_ip(ip)

    # Rate limit: resend cooldown (applied regardless of email existence)
    cooldown = check_resend_cooldown(email, "password_reset")
    if cooldown is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="验证码已发送，请稍后再试",
            headers={"Retry-After": str(cooldown)},
        )

    # Rate limit: hourly per email (applied regardless of existence)
    email_hourly = check_email_hourly_limit(email)
    if email_hourly and email_hourly >= 5:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="请求过于频繁，请稍后再试",
            headers={"Retry-After": "3600"},
        )

    # Rate limit: hourly per IP
    ip_hourly = check_ip_hourly_limit(ip_hash)
    if ip_hourly and ip_hourly >= 30:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="请求过于频繁，请稍后再试",
            headers={"Retry-After": "3600"},
        )

    # Check if email exists — but don't reveal the result
    with engine.connect() as conn:
        user = conn.execute(
            text("SELECT id FROM users WHERE email = :em LIMIT 1"),
            {"em": email},
        ).fetchone()

    if user:
        # Email exists — create code and send email
        code, record_id = create_code(email, "password_reset", ip_hash)
        success, msg, delivery_mode = send_verification_code_email(
            email, code, "password_reset"
        )
        if success:
            mark_sent(record_id)
        else:
            mark_send_failed(record_id)
    else:
        # Email doesn't exist — still sleep slightly for timing consistency
        # and create no record.  The response is identical.
        time.sleep(0.05)

    # Always return the same response
    return ForgotPasswordSendCodeResponse(
        message="如果该邮箱已注册，验证码邮件将很快送达"
    )


# ====================================================================
# POST /api/auth/password/reset
# ====================================================================

@router.post("/password/reset")
def reset_password(body: ResetPasswordRequest) -> ResetPasswordResponse:
    """Reset password with a verification code.

    On success:
    - Updates password_hash
    - Clears session_id (invalidates all existing sessions)
    - Consumes the verification code
    - Supersedes other unused codes for the same email+purpose
    All in one transaction.
    """
    email = body.email
    code = body.code
    new_password = body.new_password

    with engine.connect() as conn:
        trans = conn.begin()

        try:
            # Verify and consume the code
            ok, msg, code_id = verify_and_consume(
                email, "password_reset", code, conn=conn
            )
            if not ok:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="验证码无效或已过期",
                )

            # Update password and clear session
            hashed = hash_password(new_password)
            result = conn.execute(
                text(
                    "UPDATE users SET password_hash = :pw, session_id = NULL "
                    "WHERE email = :em"
                ),
                {"pw": hashed, "em": email},
            )

            if result.rowcount == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="验证码无效或已过期",
                )

            # Supersede any remaining unused codes for this email+purpose
            conn.execute(
                text(
                    "UPDATE auth_email_codes SET status = 'superseded' "
                    "WHERE email = :em AND purpose = :purp "
                    "  AND status IN ('pending', 'sent') AND id != :cid"
                ),
                {"em": email, "purp": "password_reset", "cid": code_id},
            )

            trans.commit()

        except HTTPException:
            trans.rollback()
            raise
        except Exception:
            trans.rollback()
            raise

    logger.info("Password reset completed for %s", mask_email(email))

    return ResetPasswordResponse(
        message="密码已重置，请重新登录"
    )
