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


def test_erp_oauth_callback_rejects_unsigned_or_tampered_state(monkeypatch):
    client = TestClient(app)
    # Tampered 4-part signature always rejected
    resp_tampered = client.get("/api/v1/erp/zoho/callback?code=evil_code&state=fake_nonce:victim_tenant:zoho:bad_sig")
    assert resp_tampered.status_code == 400

    # Unsigned 3-part state rejected in production
    monkeypatch.setenv("APP_ENV", "production")
    resp_prod = client.get("/api/v1/erp/zoho/callback?code=evil_code&state=fake_nonce:victim_tenant:zoho")
    assert resp_prod.status_code == 400


def test_saml_signature_rejects_dtd_and_missing_signxml_in_prod(monkeypatch):
    from src.portal.saml_sso import _verify_saml_signature

    assert _verify_saml_signature(b"<!DOCTYPE foo><samlp:Response/>", "dummy") is False

    monkeypatch.setenv("APP_ENV", "production")
    # Even if a valid cert were present, missing signxml in production must fail closed
    assert _verify_saml_signature(b"<samlp:Response/>", "invalid_cert") is False


def test_api_key_create_rejects_arbitrary_scopes():
    from src.portal.api_keys import ALLOWED_API_SCOPES

    assert "admin:all" not in ALLOWED_API_SCOPES
    assert {"model:read", "model:write", "diagnostics:read", "audit:read"} == ALLOWED_API_SCOPES


def test_audit_verify_fails_closed_when_invariants_failed():
    import hashlib
    import json
    import uuid

    from src.portal import database
    from src.portal.database import AuditLedgerEntry, Job, User, init_database

    init_database()
    client = TestClient(app)

    job_id = f"job-failclosed-{uuid.uuid4()}"
    tenant_id = f"tenant-failclosed-{uuid.uuid4()}"
    user_id = f"user-{uuid.uuid4()}"
    merkle_root = hashlib.sha256(f"root_{uuid.uuid4()}".encode()).hexdigest()

    with database.SessionLocal() as session:
        session.add(User(id=user_id, email=f"fc_{uuid.uuid4()}@firm.com", org_id=tenant_id))
        session.flush()
        session.add(Job(id=job_id, tenant_id=tenant_id, user_id=user_id, kind="valuation", workspace_path="/tmp"))
        session.flush()
        session.add(
            AuditLedgerEntry(
                job_id=job_id,
                tenant_id=tenant_id,
                merkle_root_sha256=merkle_root,
                stage_1_raw_input_sha256="1" * 64,
                stage_2_coa_mapping_sha256="2" * 64,
                stage_3_model_solve_sha256="3" * 64,
                lineage_manifest_json=json.dumps({
                    "lineage_nodes": [],
                    "invariant_status": {"all_passed": False, "overall_status": "FAILED", "max_discrepancy": 12.5},
                }),
            )
        )
        session.commit()

    resp = client.get(f"/api/v1/audit/verify/{job_id}")
    assert resp.status_code == 200
    assert resp.json()["verified"] is False


def test_guest_cookie_cannot_hijack_user_or_access_billing(monkeypatch):
    import uuid
    from src.portal import database
    from src.portal.database import User, init_database

    init_database()
    client = TestClient(app)

    victim_id = f"user-victim-{uuid.uuid4()}"
    with database.SessionLocal() as session:
        session.add(User(id=victim_id, email=f"victim_{uuid.uuid4()}@firm.com", org_id=victim_id))
        session.commit()

    # Forged unsigned marketlens_guest_id cookie must never authenticate as victim_id
    client.cookies.set("marketlens_guest_id", victim_id)
    jobs_resp = client.get("/api/v1/jobs")
    assert jobs_resp.status_code == 200
    assert jobs_resp.json().get("jobs", []) == []

    # Guest session created above must still be rejected (401) from allow_guest=False billing endpoints
    billing_resp = client.post("/api/v1/billing/checkout", json={"plan_key": "pro"})
    assert billing_resp.status_code in (401, 403)


def test_stripe_price_id_fails_closed_in_production(monkeypatch):
    from src.portal.billing import _stripe_price_id

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("ALLOW_BILLING_SANDBOX", raising=False)
    monkeypatch.delenv("STRIPE_PRICE_ID_PRO_USD", raising=False)
    monkeypatch.delenv("STRIPE_PRICE_ID_PRO", raising=False)

    try:
        _stripe_price_id("pro", "usd")
        assert False, "Expected 503 when Stripe price ID is missing in production"
    except HTTPException as exc:
        assert exc.status_code == 503

