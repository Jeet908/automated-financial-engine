"""Central runtime configuration: environment detection and secret loading.

Production must never fall back to placeholder or hard-coded secrets. Outside
production, development placeholders are allowed so local runs and tests work
without real credentials.
"""
from __future__ import annotations

import os

PRODUCTION_ENV_NAMES = frozenset({"production", "prod"})
# Env vars that free/managed hosts set automatically. Any of them means we are
# deployed, so production safeguards switch on even if APP_ENV was forgotten.
PLATFORM_MARKERS = ("RAILWAY_ENVIRONMENT", "RENDER", "KOYEB_APP_NAME", "FLY_APP_NAME", "SPACE_ID")


class MissingSecretError(RuntimeError):
    """Raised when a required secret is absent in production."""


def is_production() -> bool:
    app_env = os.environ.get("APP_ENV", "").strip().lower()
    if app_env in PRODUCTION_ENV_NAMES:
        return True
    return any(os.environ.get(name, "").strip() for name in PLATFORM_MARKERS)


DEFAULT_PUBLIC_URL = "https://valucore.onrender.com"


def public_app_url() -> str:
    """The one public address of the app. Changing domain = changing PUBLIC_APP_URL."""
    return (os.environ.get("PUBLIC_APP_URL", "").strip() or DEFAULT_PUBLIC_URL).rstrip("/")


def client_ip(headers, fallback: str) -> str:
    """Best-effort visitor IP for rate limiting.

    CF-Connecting-IP is trusted only when TRUST_CLOUDFLARE=1 (the app sits behind
    Cloudflare); otherwise anyone could forge it on a direct request.
    """
    if os.environ.get("TRUST_CLOUDFLARE", "").strip() == "1":
        cf_ip = (headers.get("cf-connecting-ip") or "").strip()
        if cf_ip:
            return cf_ip
    forwarded = (headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return forwarded or fallback


def on_managed_platform() -> bool:
    """True when a hosting platform's edge router fronts the app."""
    return any(os.environ.get(name, "").strip() for name in PLATFORM_MARKERS)


def credential(name: str, dev_placeholder: str) -> str:
    """Return env var `name`; use `dev_placeholder` only outside production."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    if is_production():
        raise MissingSecretError(f"{name} is not configured; this integration is unavailable in production.")
    return dev_placeholder
