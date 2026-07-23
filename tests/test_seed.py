"""Tests for app.db.seed — environment-gated account seeding."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from app.db import seed as mod


# ======================================================================
# Mock connection
# ======================================================================

class FakeConnection:
    def __init__(self, scalar_result=0):
        self.scalar_count = scalar_result
        self.statements: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def execute(self, statement, params=None):
        self.statements.append(str(statement))
        return self

    def scalar(self):
        return self.scalar_count

    def commit(self):
        pass


# ======================================================================
# seed_dev_accounts
# ======================================================================

def test_dev_seed_creates_5_accounts_when_conditions_met():
    """development + ENABLE_DEV_SEED=1 + empty table → 5 created."""
    # We need to mock both engine.connect (for count check) and the insert
    conn = FakeConnection(scalar_result=0)

    with patch.object(mod, "engine") as mock_engine:
        mock_engine.connect.return_value = conn
        # Also mock _insert_user to avoid bcrypt overhead and verify call count
        with patch.object(mod, "_insert_user") as mock_insert:
            result = mod.seed_dev_accounts("development", True)

    assert result == 5
    assert mock_insert.call_count == 5
    # Verify the correct accounts were passed
    emails = [call.args[1] for call in mock_insert.call_args_list]
    assert "admin@talentmatch.cn" in emails
    assert "hr_zhang@talentmatch.cn" in emails


def test_dev_seed_skips_when_enable_dev_seed_false():
    """development + ENABLE_DEV_SEED=0 + empty table → 0 created."""
    with patch.object(mod, "_insert_user") as mock_insert:
        result = mod.seed_dev_accounts("development", False)
    assert result == 0
    mock_insert.assert_not_called()


def test_dev_seed_skips_when_not_dev_or_test():
    """production + ENABLE_DEV_SEED=1 + empty table → 0 created."""
    with patch.object(mod, "_insert_user") as mock_insert:
        result = mod.seed_dev_accounts("production", True)
    assert result == 0
    mock_insert.assert_not_called()


def test_dev_seed_skips_when_staging_app_env():
    """staging + ENABLE_DEV_SEED=1 + empty table → 0 created."""
    with patch.object(mod, "_insert_user") as mock_insert:
        result = mod.seed_dev_accounts("staging", True)
    assert result == 0
    mock_insert.assert_not_called()


def test_dev_seed_skips_when_table_not_empty():
    """development + ENABLE_DEV_SEED=1 + 3 existing users → 0 created."""
    conn = FakeConnection(scalar_result=3)
    with patch.object(mod, "engine") as mock_engine:
        mock_engine.connect.return_value = conn
        with patch.object(mod, "_insert_user") as mock_insert:
            result = mod.seed_dev_accounts("development", True)
    assert result == 0
    mock_insert.assert_not_called()


def test_dev_seed_works_in_test_env():
    """test + ENABLE_DEV_SEED=1 + empty table → 5 created."""
    conn = FakeConnection(scalar_result=0)
    with patch.object(mod, "engine") as mock_engine:
        mock_engine.connect.return_value = conn
        with patch.object(mod, "_insert_user") as mock_insert:
            result = mod.seed_dev_accounts("test", True)
    assert result == 5
    assert mock_insert.call_count == 5


# ======================================================================
# create_admin_from_env
# ======================================================================

def test_admin_from_env_creates_admin_when_both_set_and_empty():
    """ADMIN_EMAIL + ADMIN_PASSWORD set + empty table → 1 admin created."""
    conn = FakeConnection(scalar_result=0)
    with patch.object(mod, "engine") as mock_engine:
        mock_engine.connect.return_value = conn
        with patch.object(mod, "_insert_user") as mock_insert:
            result = mod.create_admin_from_env(
                "admin@corp.com", "SecurePass123"
            )
    assert result == 1
    mock_insert.assert_called_once_with(
        "管理员", "admin@corp.com", "SecurePass123", "admin"
    )


def test_admin_from_env_skips_when_email_missing():
    """ADMIN_EMAIL=None + ADMIN_PASSWORD set → 0 created."""
    with patch.object(mod, "_insert_user") as mock_insert:
        result = mod.create_admin_from_env(None, "SecurePass123")
    assert result == 0
    mock_insert.assert_not_called()


def test_admin_from_env_skips_when_password_missing():
    """ADMIN_EMAIL set + ADMIN_PASSWORD=None → 0 created."""
    with patch.object(mod, "_insert_user") as mock_insert:
        result = mod.create_admin_from_env("admin@corp.com", None)
    assert result == 0
    mock_insert.assert_not_called()


def test_admin_from_env_skips_when_both_empty():
    """ADMIN_EMAIL=None + ADMIN_PASSWORD=None → 0 created."""
    with patch.object(mod, "_insert_user") as mock_insert:
        result = mod.create_admin_from_env(None, None)
    assert result == 0
    mock_insert.assert_not_called()


def test_admin_from_env_skips_when_table_not_empty():
    """ADMIN_EMAIL + ADMIN_PASSWORD set + 2 existing users → 0 created."""
    conn = FakeConnection(scalar_result=2)
    with patch.object(mod, "engine") as mock_engine:
        mock_engine.connect.return_value = conn
        with patch.object(mod, "_insert_user") as mock_insert:
            result = mod.create_admin_from_env(
                "admin@corp.com", "SecurePass123"
            )
    assert result == 0
    mock_insert.assert_not_called()


def test_admin_from_env_works_in_production():
    """production + ADMIN_EMAIL + ADMIN_PASSWORD + empty table → admin created."""
    conn = FakeConnection(scalar_result=0)
    with patch.object(mod, "engine") as mock_engine:
        mock_engine.connect.return_value = conn
        with patch.object(mod, "_insert_user") as mock_insert:
            result = mod.create_admin_from_env(
                "admin@corp.com", "ProdPass456"
            )
    assert result == 1
    mock_insert.assert_called_once()


def test_admin_from_env_normalizes_email():
    """Email is lowercased before insertion."""
    conn = FakeConnection(scalar_result=0)
    with patch.object(mod, "engine") as mock_engine:
        mock_engine.connect.return_value = conn
        with patch.object(mod, "_insert_user") as mock_insert:
            mod.create_admin_from_env("Admin@Corp.COM", "Pass123")
    call = mock_insert.call_args
    assert call.args[1] == "admin@corp.com"  # positional arg index 1 = email


# ======================================================================
# _users_count
# ======================================================================

def test_users_count_returns_zero():
    conn = FakeConnection(scalar_result=0)
    with patch.object(mod, "engine") as mock_engine:
        mock_engine.connect.return_value = conn
        assert mod._users_count() == 0


def test_users_count_returns_five():
    conn = FakeConnection(scalar_result=5)
    with patch.object(mod, "engine") as mock_engine:
        mock_engine.connect.return_value = conn
        assert mod._users_count() == 5
