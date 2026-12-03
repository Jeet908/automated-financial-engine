"""
Tests for the Autonomous Continuous Security & Self-Debug Watchdog.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app import app
from src.observability.security_watchdog import SecurityAndDebugWatchdog


def test_watchdog_flags_insecure_production_flags(monkeypatch):
    wd = SecurityAndDebugWatchdog()
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOW_BILLING_SANDBOX", "1")
    monkeypatch.delenv("TOKEN_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("SESSION_SECRET", raising=False)

    report = wd.audit_security_posture()
    assert report["status"] == "critical"
    assert report["security_score"] < 100.0
    failed = {c["name"] for c in report["checks"] if not c["passed"]}
    assert "production_sandbox_lockout" in failed
    assert "token_encryption_key_configured" in failed
    assert "session_secret_configured" in failed


def test_watchdog_passes_when_production_secrets_configured(monkeypatch):
    wd = SecurityAndDebugWatchdog()
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("ALLOW_BILLING_SANDBOX", raising=False)
    monkeypatch.setenv("SESSION_SECRET", "prod-session-secret-32-chars-minimum-ok")
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", "prod-fernet-key-placeholder")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_dummy")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_dummy")

    report = wd.audit_security_posture()
    assert report["status"] == "secure"
    assert report["security_score"] == 100.0


def test_watchdog_captures_sanitized_incident_and_health_endpoint():
    wd = SecurityAndDebugWatchdog()
    inc = wd.capture_runtime_incident(
        category="unhandled_500",
        route="/api/v1/model/live-scrape",
        exc_type="ValueError",
        summary="Sample failure",
    )
    assert inc["category"] == "unhandled_500"
    assert wd.audit_security_posture()["incident_count"] == 1

    client = TestClient(app)
    resp = client.get("/api/v1/health/security-watchdog")
    assert resp.status_code == 200
    data = resp.json()
    assert "security_score" in data
    assert "checks" in data


def test_ops_endpoints_require_admin_token_when_configured(monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", "super-secret-ops-token")
    client = TestClient(app)

    assert client.get("/api/v1/health/security-watchdog").status_code == 403
    assert client.post("/api/v1/market/sync").status_code == 403

    ok_resp = client.get(
        "/api/v1/health/security-watchdog",
        headers={"X-Admin-Token": "super-secret-ops-token"},
    )
    assert ok_resp.status_code == 200
    assert "security_score" in ok_resp.json()
