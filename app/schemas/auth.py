"""Pydantic schemas for authentication API requests and responses."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

# ---------------------------------------------------------------------------
# Shared validation helpers
# ---------------------------------------------------------------------------

_PASSWORD_MIN_LENGTH = 8
_BCRYPT_MAX_BYTES = 72

# Simple email regex as a backup for EmailStr
_EMAIL_RE = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


def validate_password_strength(password: str) -> str:
    """Validate password rules and return the normalized password.

    Rules (enforced server-side):
    - At least 8 characters
    - At least two of: letters, digits, symbols
    - UTF-8 byte length ≤ 72 (bcrypt limit)
    - Not all whitespace

    Raises ValueError with a user-facing message on failure.
    """
    if not password or not password.strip():
        raise ValueError("密码不能为空或全空白")

    if len(password) < _PASSWORD_MIN_LENGTH:
        raise ValueError(f"密码长度不能少于 {_PASSWORD_MIN_LENGTH} 位")

    # Count character classes
    has_letter = any(c.isalpha() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_symbol = any(not c.isspace() and not c.isalnum() for c in password)
    classes = sum([has_letter, has_digit, has_symbol])
    if classes < 2:
        raise ValueError("密码必须包含字母、数字、符号中的至少两类")

    # Bcrypt 72-byte limit
    if len(password.encode("utf-8")) > _BCRYPT_MAX_BYTES:
        raise ValueError("密码过长，请使用不超过72字节的密码")

    return password


def validate_name(name: str | None) -> str:
    """Validate and normalize display name.

    Returns the trimmed name.  Raises ValueError on failure.
    """
    if not name:
        raise ValueError("姓名不能为空")
    name = name.strip()
    if len(name) < 2:
        raise ValueError("姓名至少需要 2 个字符")
    if len(name) > 120:
        raise ValueError("姓名不能超过 120 个字符")
    return name


def validate_email_str(email: str | None) -> str:
    """Lowercase + strip email; validate format and length."""
    if not email:
        raise ValueError("邮箱不能为空")
    email = email.strip().lower()
    if len(email) > 254:
        raise ValueError("邮箱地址不能超过 254 个字符")
    if not _EMAIL_RE.match(email):
        raise ValueError("邮箱格式不正确")
    return email


# ---------------------------------------------------------------------------
# Login (existing — kept for completeness)
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=1, max_length=254)
    password: str = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Register — send code
# ---------------------------------------------------------------------------


class RegisterSendCodeRequest(BaseModel):
    email: str = Field(..., min_length=1, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return validate_email_str(v)


class SendCodeResponse(BaseModel):
    message: str
    expires_in: int
    resend_after: int


# ---------------------------------------------------------------------------
# Register — complete
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=1, max_length=254)
    password: str = Field(..., min_length=1, max_length=256)
    code: str = Field(..., min_length=1, max_length=10)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return validate_email_str(v)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, v: str) -> str:
        return validate_name(v)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return validate_password_strength(v)


class RegisterUserInfo(BaseModel):
    id: int
    name: str
    email: str
    role: str


class RegisterResponse(BaseModel):
    message: str
    user: RegisterUserInfo


# ---------------------------------------------------------------------------
# Forgot password — send code
# ---------------------------------------------------------------------------


class ForgotPasswordSendCodeRequest(BaseModel):
    email: str = Field(..., min_length=1, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return validate_email_str(v)


class ForgotPasswordSendCodeResponse(BaseModel):
    message: str


# ---------------------------------------------------------------------------
# Reset password
# ---------------------------------------------------------------------------


class ResetPasswordRequest(BaseModel):
    email: str = Field(..., min_length=1, max_length=254)
    code: str = Field(..., min_length=1, max_length=10)
    new_password: str = Field(..., min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return validate_email_str(v)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return validate_password_strength(v)


class ResetPasswordResponse(BaseModel):
    message: str
