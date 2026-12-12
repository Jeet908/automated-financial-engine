"""Central runtime configuration: environment detection and secret loading.

Production must never fall back to placeholder or hard-coded secrets. Outside
production, development placeholders are allowed so local runs and tests work
without real credentials.
"""
from __future__ import annotations

import os

PRODUCTION_ENV_NAMES = frozenset({"production", "prod"})


class MissingSecretError(RuntimeError):
    """Raised when a required secret is absent in production."""


def is_production() -> bool:
    app_env = os.environ.get("APP_ENV", "").strip().lower()
    return app_env in PRODUCTION_ENV_NAMES or bool(os.environ.get("RAILWAY_ENVIRONMENT", "").strip())


def credential(name: str, dev_placeholder: str) -> str:
    """Return env var `name`; use `dev_placeholder` only outside production."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    if is_production():
        raise MissingSecretError(f"{name} is not configured; this integration is unavailable in production.")
    return dev_placeholder
