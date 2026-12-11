import os
os.environ.setdefault("DATABASE_URL", "sqlite:///./member4-test-import.db")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import Session

from src.db.base import Base
from src.db.session import get_db
from src.member4.api.router import router
from src.member4.models import AuditLog, ConfigSetting
from src.models.user import User


def make_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    table_names = [
        "users", "message_templates", "notifications", "settlement_files", "settlement_records",
        "reconciliation_reports", "reconciliation_differences", "audit_log", "config_settings",
    ]
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[name] for name in table_names])
    session = Session(engine)

    def override_db():
        yield session

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = override_db
    return TestClient(app), session


def admin_headers(role="admin"):
    return {"X-Actor-Id": "staff-1", "X-Role": role}


def test_support_can_block_account_and_action_is_audited():
    client, db = make_client()
    user = User(full_name="Test User", phone_number="01000000000", email="test@example.com", password_hash="hash", role="customer", status="active")
    db.add(user)
    db.commit()
    response = client.post(f"/api/v1/admin/accounts/{user.id}/block", json={"reason": "Fraud review"}, headers=admin_headers("support"))
    assert response.status_code == 200
    assert response.json()["status"] == "blocked"
    assert db.query(AuditLog).filter_by(action="ACCOUNT_BLOCKED").count() == 1


def test_admin_cannot_use_support_only_account_action():
    client, db = make_client()
    user = User(full_name="Test User", phone_number="01000000001", email="test2@example.com", password_hash="hash", role="customer", status="active")
    db.add(user)
    db.commit()
    response = client.post(f"/api/v1/admin/accounts/{user.id}/block", json={"reason": "Fraud review"}, headers=admin_headers("admin"))
    assert response.status_code == 403


def test_config_update_validates_values_and_writes_audit_record():
    client, db = make_client()
    response = client.put("/api/v1/admin/config/payment_limits", json={"value": {"basic_daily": 5000, "verified_daily": 30000}}, headers=admin_headers())
    assert response.status_code == 200
    assert db.query(ConfigSetting).filter_by(key="payment_limits").count() == 1
    assert db.query(AuditLog).filter_by(action="CONFIG_UPDATED").count() == 1
    invalid = client.put("/api/v1/admin/config/fee_rules", json={"value": {"service_fee": -1}}, headers=admin_headers())
    assert invalid.status_code == 422


def test_audit_log_is_readable_by_authorized_admin():
    client, db = make_client()
    db.add(AuditLog(actor_id="system", action="PAYMENT_SETTLED", entity_type="payment", entity_reference="P-1", outcome="SUCCESS", details={}))
    db.commit()
    response = client.get("/api/v1/admin/audit", headers=admin_headers())
    assert response.status_code == 200
    assert response.json()[0]["action"] == "PAYMENT_SETTLED"


def test_notification_list_and_detail_endpoints():
    from src.member4.models import Notification
    from uuid import uuid4

    client, db = make_client()
    row = Notification(payment_reference="P-200", recipient="+201000", channel="sms", template_code="PAYMENT_OUTCOME", payload={"message": "done"}, status="Delivered", attempts=1)
    db.add(row)
    db.commit()
    listing = client.get("/api/v1/admin/notifications", headers=admin_headers())
    detail = client.get(f"/api/v1/admin/notifications/{row.id}", headers=admin_headers())
    missing = client.get(f"/api/v1/admin/notifications/{uuid4()}", headers=admin_headers())
    assert listing.status_code == 200 and listing.json()[0]["payment_reference"] == "P-200"
    assert detail.status_code == 200 and detail.json()["attempts"] == 1
    assert missing.status_code == 404


def test_reconciliation_upload_persists_report_and_differences():
    client, db = make_client()
    response = client.post(
        "/api/v1/admin/reconciliation/upload",
        data={
            "biller_code": "ELECTRICITY",
            "business_date": "2026-12-10",
            "paylink_records_json": '[{"payment_reference":"P-300","amount":"10.00","status":"Failed"}]',
        },
        files={"file": ("settlement.csv", b"payment_reference,amount,status\nP-300,10.00,Completed\n", "text/csv")},
        headers=admin_headers(),
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["difference_rows"] == 1
    report = client.get(f"/api/v1/admin/reconciliation/{payload['report_id']}", headers=admin_headers())
    assert report.status_code == 200
    assert report.json()["differences"][0]["difference_type"] == "STATUS_MISMATCH"


def test_final_payment_event_rejects_unknown_without_broker_call():
    client, db = make_client()
    response = client.post(
        "/api/v1/admin/events/payment-finalized",
        json={"event_id": "b9f7cc8e-08f0-4e55-a6fb-f9304cb2a912", "payment_reference": "P-400", "status": "Unknown", "recipients": {"sms": "+201000", "push": "device"}},
        headers=admin_headers(),
    )
    assert response.status_code == 422


def test_daily_statistics_explains_missing_payment_read_model():
    client, db = make_client()
    response = client.get("/api/v1/admin/statistics/daily?day=2026-12-10", headers=admin_headers())
    assert response.status_code == 200
    assert response.json()["status"] == "payment_read_model_not_available"


def test_final_payment_event_accepts_email_recipient(monkeypatch):
    import asyncio
    import src.member4.api.router as member4_router

    published = []

    async def fake_publish(event):
        published.append(event)

    monkeypatch.setattr(member4_router, "publish_payment_finalized", fake_publish)
    client, db = make_client()
    response = client.post(
        "/api/v1/admin/events/payment-finalized",
        json={
            "event_id": "b9f7cc8e-08f0-4e55-a6fb-f9304cb2a913",
            "payment_reference": "P-EMAIL-1",
            "status": "Completed",
            "recipients": {"sms": "+201000", "email": "customer@example.com", "push": "device-1"},
        },
        headers=admin_headers(),
    )
    assert response.status_code == 202, response.text
    assert len(published) == 1
    assert published[0]["recipients"]["email"] == "customer@example.com"


def test_final_payment_event_rejects_unsupported_recipient_channel():
    client, db = make_client()
    response = client.post(
        "/api/v1/admin/events/payment-finalized",
        json={
            "event_id": "b9f7cc8e-08f0-4e55-a6fb-f9304cb2a914",
            "payment_reference": "P-BAD-CHANNEL",
            "status": "Completed",
            "recipients": {"fax": "123"},
        },
        headers=admin_headers(),
    )
    assert response.status_code == 422
