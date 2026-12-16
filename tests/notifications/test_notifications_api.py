from types import SimpleNamespace
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, require_admin
from src.notifications.dependencies import get_notification_service
from src.notifications.router import router
from src.notifications.service import NotificationService
from tests.notifications.test_notifications_service import (
    FakeContacts,
    InMemoryNotificationRepo,
    InMemoryTemplateRepo,
    RecordingSender,
)


def _make_client(role: str = "CUSTOMER"):
    user = SimpleNamespace(id=uuid4(), role=role, status="ACTIVE")
    service = NotificationService(
        notifications=InMemoryNotificationRepo(),
        templates=InMemoryTemplateRepo(),
        contacts=FakeContacts(user.id),
        senders={"SMS": RecordingSender(), "PUSH": RecordingSender()},
    )
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_notification_service] = lambda: service
    if role == "ADMIN":
        app.dependency_overrides[require_admin] = lambda: user
    return TestClient(app), user, service


def test_customer_lists_own_notifications():
    client, user, service = _make_client("CUSTOMER")
    service.notify_payment_completed(
        user_id=user.id,
        payment_id=uuid4(),
        reference="PL-123",
        total_amount=100,
    )

    resp = client.get("/notifications")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_admin_can_upsert_template_and_customer_cannot():
    customer_client, _, _ = _make_client("CUSTOMER")
    assert (
        customer_client.post(
            "/notifications/templates",
            json={"code": "X", "channel": "SMS", "body": "Hi"},
        ).status_code
        == 403
    )

    admin_client, _, _ = _make_client("ADMIN")
    resp = admin_client.post(
        "/notifications/templates",
        json={"code": "PAYMENT_COMPLETED", "channel": "SMS", "body": "Done {reference}"},
    )
    assert resp.status_code == 201
    assert resp.json()["code"] == "PAYMENT_COMPLETED"

    list_resp = admin_client.get("/notifications/templates")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1


def test_support_can_trigger_retry_run():
    client, _, _ = _make_client("SUPPORT")
    resp = client.post("/notifications/retry")
    assert resp.status_code == 200
    assert resp.json() == {"processed": 0}
