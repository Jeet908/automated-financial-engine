"""Production must refuse placeholder or malformed secrets; development keeps working."""
from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from src.runtime_config import MissingSecretError, credential, is_production


@pytest.fixture
def prod(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("RAILWAY_ENVIRONMENT", raising=False)


@pytest.fixture
def dev(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("RAILWAY_ENVIRONMENT", raising=False)


def test_railway_environment_counts_as_production(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    assert is_production() is True


def test_credential_uses_placeholder_only_in_dev(dev, monkeypatch):
    monkeypatch.delenv("XERO_CLIENT_SECRET", raising=False)
    assert credential("XERO_CLIENT_SECRET", "mock") == "mock"


def test_credential_refuses_placeholder_in_production(prod, monkeypatch):
    monkeypatch.delenv("XERO_CLIENT_SECRET", raising=False)
    with pytest.raises(MissingSecretError):
        credential("XERO_CLIENT_SECRET", "mock")


def test_credential_returns_real_value_in_production(prod, monkeypatch):
    monkeypatch.setenv("XERO_CLIENT_SECRET", "  real-secret  ")
    assert credential("XERO_CLIENT_SECRET", "mock") == "real-secret"


def test_erp_adapter_fails_fast_without_credentials_in_production(prod, monkeypatch):
    from src.erp.xero_adapter import XeroAdapter

    monkeypatch.delenv("XERO_CLIENT_ID", raising=False)
    with pytest.raises(MissingSecretError):
        XeroAdapter()


def test_session_secret_required_in_production(prod, monkeypatch):
    from src.portal.security import load_session_secret

    monkeypatch.delenv("SESSION_SECRET", raising=False)
    with pytest.raises(MissingSecretError):
        load_session_secret()


def test_token_encryption_rejects_malformed_key(dev, monkeypatch):
    from src.portal.database import _get_fernet

    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", "not-a-valid-fernet-key")
    with pytest.raises(MissingSecretError):
        _get_fernet()


def test_token_encryption_requires_some_secret_in_production(prod, monkeypatch):
    from src.portal.database import _get_fernet

    monkeypatch.delenv("TOKEN_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    with pytest.raises(MissingSecretError):
        _get_fernet()


def test_token_encryption_round_trips_with_valid_key(prod, monkeypatch):
    from src.portal.database import decrypt_token, encrypt_token

    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    assert decrypt_token(encrypt_token("oauth-token")) == "oauth-token"


def test_production_never_falls_back_to_sqlite(prod, monkeypatch):
    import src.portal.database as database

    class BrokenPostgresEngine:
        class dialect:
            name = "postgresql"

        def dispose(self):
            raise AssertionError("must not dispose/replace the primary engine in production")

    def boom(_engine):
        raise ConnectionError("postgres unreachable")

    monkeypatch.setattr(database, "_database_initialized", False)
    monkeypatch.setattr(database, "_engine", BrokenPostgresEngine())
    monkeypatch.setattr(database.Base.metadata, "create_all", boom)
    with pytest.raises(ConnectionError):
        database.init_database()
