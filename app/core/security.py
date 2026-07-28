"""Authentication & authorization utilities.

JWT-based auth with single-session enforcement:
- A new session_id is generated on every login and stored in the DB.
- The JWT carries that session_id.
- Every authenticated request verifies the JWT session_id matches the DB.
- If someone else logs in with the same account, the old session_id is
  overwritten → the old JWT immediately becomes invalid → 互斥登入（单点登录强制）.
"""

from __future__ import annotations

import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import text

from app.db.session import engine

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SECRET_KEY: str = os.getenv("JWT_SECRET", "xh202621-dev-secret-change-in-production")
ALGORITHM: str = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

# ---------------------------------------------------------------------------
# HTTP Bearer scheme (used by Swagger UI "Authorize" button)
# ---------------------------------------------------------------------------
security_scheme = HTTPBearer(
    scheme_name="Bearer",
    description="登录成功后把 Token 粘贴到这里即可访问需认证的接口",
    auto_error=False,  # allow cookie fallback
)

AUTH_COOKIE_NAME = "talentmatch_token"
AUTH_COOKIE_MAX_AGE = ACCESS_TOKEN_EXPIRE_MINUTES * 60  # seconds


# ====================================================================
# Public helpers
# ====================================================================

def hash_password(password: str) -> str:
    """Return bcrypt hash of *password*."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Return True if *plain_password* matches *hashed_password*."""
    return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())


def create_access_token(user_id: int, role: str, session_id: str) -> str:
    """Create a signed JWT carrying user identity + current session id."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "sid": session_id,          # session_id — validates single-session
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def generate_session_id() -> str:
    """Return a cryptographically random session id (64 hex chars)."""
    return secrets.token_hex(32)


# ====================================================================
# FastAPI dependencies (the "gatekeepers")
# ====================================================================

def _verify_db_session(user_id: int, session_id: str) -> bool:
    """Return True if *session_id* is still the active session for *user_id*.

    This is the single-session enforcement point: if anyone logged in with
    the same account after this token was issued, the DB session_id has
    already been overwritten and this check will fail.
    """
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT session_id, is_active FROM users WHERE id = :uid"),
                {"uid": user_id},
            ).fetchone()
    except Exception:
        logger.exception("DB unreachable during session check for user %s", user_id)
        return False

    if row is None:
        return False
    if not row.is_active:
        return False
    return row.session_id == session_id


def _decode_and_verify(token: str) -> dict:
    """Core JWT decode + DB session verification.  Returns ``{user_id, role}``.

    Raises HTTPException(401) on any failure.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="请先登录",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id_str: str | None = payload.get("sub")
        session_id: str | None = payload.get("sid")
        role: str = payload.get("role", "user")
    except JWTError:
        logger.warning("JWT decode failed")
        raise credentials_exception from None

    if user_id_str is None or session_id is None:
        raise credentials_exception

    try:
        user_id = int(user_id_str)
    except ValueError:
        raise credentials_exception from None

    if not _verify_db_session(user_id, session_id):
        logger.info(
            "Session rejected for user %s — session was invalidated",
            user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="会话已失效，您的账号在另一处登录了，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {"user_id": user_id, "role": role}


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> dict:
    """FastAPI dependency — validates JWT from ``Authorization: Bearer`` header.

    Raises 401 if no token or invalid.
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _decode_and_verify(credentials.credentials)


def get_current_user_cookie(
    request: Request,
) -> dict:
    """FastAPI dependency — validates JWT from ``talentmatch_token`` cookie.

    Used by admin HTML page routes so browser navigation works without
    a manually-attached Bearer header.

    Raises 401 if no cookie or invalid token.
    """
    token = request.cookies.get(AUTH_COOKIE_NAME)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _decode_and_verify(token)


def get_current_user_header_or_cookie(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> dict:
    """FastAPI dependency — validates JWT from Bearer header OR cookie.

    Tries the Authorization header first (for API calls), then falls back
    to the cookie (for browser navigation).
    """
    token: str | None = None

    if credentials is not None:
        token = credentials.credentials
    if token is None:
        token = request.cookies.get(AUTH_COOKIE_NAME)

    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _decode_and_verify(token)


def get_current_admin(
    user: dict = Depends(get_current_user),
) -> dict:
    """Same as *get_current_user* but additionally requires role == 'admin'."""
    if user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限",
        )
    return user


def get_current_admin_cookie(
    request: Request,
) -> dict:
    """Admin auth via cookie — used by admin HTML page routes.

    Reads the JWT from the ``talentmatch_token`` cookie and verifies the
    admin role.  This lets browser navigation to ``/admin`` work without
    a manually-attached Bearer header.
    """
    token = request.cookies.get(AUTH_COOKIE_NAME)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = _decode_and_verify(token)
    if user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限",
        )
    return user


def get_current_admin_header_or_cookie(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> dict:
    """FastAPI dependency — admin auth via Bearer header OR cookie.

    Used by ``/api/admin/*`` endpoints so both API clients (Bearer) and
    browser-based admin pages (Cookie, including SSE EventSource which
    cannot attach custom headers) work.

    Tries the Authorization header first (API calls), then falls back
    to the cookie (browser navigation / inline fetches).
    """
    token: str | None = None

    if credentials is not None:
        token = credentials.credentials
    if token is None:
        token = request.cookies.get(AUTH_COOKIE_NAME)

    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = _decode_and_verify(token)
    if user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限",
        )
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        HTTPBearer(auto_error=False)
    ),
) -> dict | None:
    """Return the user payload if a valid token is present, else None."""
    if credentials is None:
        return None
    try:
        return get_current_user(credentials)
    except HTTPException:
        return None
