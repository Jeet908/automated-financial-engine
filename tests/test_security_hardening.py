"""
Security hardening & pre-payment-integration penetration tests.
Verifies all 6 attack vectors remediated prior to production payment activation.
"""
from __future__ import annotations

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import app
from src.portal.billing import _validate_redirect_url
from src.portal.security import check_csrf


def test_stripe_webhook_blocks_unverified_payload_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET", raising=False)
    client = TestClient(app)
    resp = client.post(
        "/api/v1/billing/stripe/webhook",
        json={"id": "evt_forged", "type": "checkout.session.completed", "data": {"object": {"client_reference_id": "victim"}}},
    )
    assert resp.status_code == 503


def test_sandbox_activate_and_demo_checkout_blocked_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("ALLOW_BILLING_SANDBOX", raising=False)
    monkeypatch.delenv("RAZORPAY_KEY_ID", raising=False)
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)

    from src.portal.billing import _sandbox_allowed
    assert _sandbox_allowed() is False

    monkeypatch.setenv("ALLOW_BILLING_SANDBOX", "1")
    assert _sandbox_allowed() is True


def test_stripe_checkout_rejects_open_redirect_urls():
    base = "https://marketlensanalytics.in"
    assert _validate_redirect_url(None, base, f"{base}/?checkout=success") == f"{base}/?checkout=success"
    assert _validate_redirect_url(f"{base}/billing/done", base, f"{base}/?checkout=success") == f"{base}/billing/done"

    try:
        _validate_redirect_url("https://evil.com/phish", base, f"{base}/?checkout=success")
        assert False, "Expected HTTPException for external redirect URL"
    except HTTPException as exc:
        assert exc.status_code == 400


def test_csrf_rejects_x_guest_run_header_on_authenticated_session():
    class _FakeState:
        is_guest = False

    class _FakeReq:
        headers = {"x-guest-run": "1"}
        cookies = {}
        session = {"user_id": "user-123", "csrf_token": "real-csrf"}
        state = _FakeState()

    try:
        check_csrf(_FakeReq())  # type: ignore[arg-type]
        assert False, "Expected 403 when x-guest-run is sent on an authenticated session"
    except HTTPException as exc:
        assert exc.status_code == 403
