"""Pydantic schemas for admin email management."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Email settings
# ---------------------------------------------------------------------------


class EmailSettingsUpdate(BaseModel):
    """Fields for updating email settings.  All optional — only provided
    fields are changed.  ``auth_secret`` is the raw value to encrypt;
    empty string / null means "keep current value"."""
    enabled: bool | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_security: str | None = None  # ssl | starttls
    smtp_username: str | None = None
    auth_secret: str | None = None  # raw value to encrypt
    clear_auth_secret: bool = False  # explicit clear action
    from_email: str | None = None
    from_name: str | None = None
    reply_to: str | None = None
    timeout_seconds: int | None = None


class EmailSettingsResponse(BaseModel):
    """Public-safe settings response.  NEVER returns the raw auth secret."""
    enabled: bool
    smtp_host: str
    smtp_port: int
    smtp_security: str
    smtp_username: str
    auth_secret_configured: bool
    auth_secret_preview: str  # e.g. "ab****cd"
    from_email: str
    from_name: str
    reply_to: str
    timeout_seconds: int
    delivery_mode: str  # effective mode: smtp | capture
    updated_at: str | None = None
    updated_by: str | None = None


class EmailTestRequest(BaseModel):
    recipient: str = Field(..., min_length=1, max_length=254)


class EmailTestResponse(BaseModel):
    success: bool
    message: str
    delivery_mode: str


# ---------------------------------------------------------------------------
# Verification code list / reveal
# ---------------------------------------------------------------------------


class VerificationCodeItem(BaseModel):
    id: int
    email_masked: str  # partial mask, e.g. "us***@example.com"
    purpose: str
    status: str
    attempt_count: int
    max_attempts: int
    expires_at: str | None
    sent_at: str | None
    consumed_at: str | None
    created_at: str | None
    requested_ip_masked: str | None
    can_reveal: bool  # True if ciphertext is still retained


class VerificationCodeListResponse(BaseModel):
    items: list[VerificationCodeItem]
    total: int
    page: int
    page_size: int


class VerificationCodeRevealResponse(BaseModel):
    id: int
    code: str  # the plaintext code
    expires_in_seconds: int  # seconds remaining before expiry (0 = expired)
    message: str
