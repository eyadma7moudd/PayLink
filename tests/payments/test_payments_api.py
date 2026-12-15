from decimal import Decimal
from types import SimpleNamespace
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user
from src.payments.dependencies import (
    get_payment_repository,
    get_payment_service,
    get_refund_service,
)
from src.payments.errors import register_exception_handlers
from src.payments.ports import BillerTimeoutError
from src.payments.refunds.service import RefundService
from src.payments.router import router
from tests.payments.fakes import FakeBillers, FakeRefundRepo, FakeRefundWallet
from tests.payments.test_payment_service import NOW, Harness


def fake_current_user(
    x_user_id: Annotated[str | None, Header()] = None,
    x_user_role: Annotated[str | None, Header()] = None,
):
    if not x_user_id or not x_user_role:
        raise HTTPException(status_code=401, detail="Authentication required")
    return SimpleNamespace(id=UUID(x_user_id), role=x_user_role.upper())


def make_api(**harness_kwargs):
    h = Harness(**harness_kwargs)
    refund_wallet = FakeRefundWallet()
    refunds = RefundService(
        payments=h.repo,
        refunds=FakeRefundRepo(),
        wallet=refund_wallet,
        clock=lambda: NOW,
    )
    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)
    app.dependency_overrides[get_current_user] = fake_current_user
    app.dependency_overrides[get_payment_service] = lambda: h.service
    app.dependency_overrides[get_refund_service] = lambda: refunds
    app.dependency_overrides[get_payment_repository] = lambda: h.repo
    return SimpleNamespace(h=h, client=TestClient(app), refund_wallet=refund_wallet)


def headers(user_id, role, key=None):
    result = {"X-User-Id": str(user_id), "X-User-Role": role}
    if key:
        result["Idempotency-Key"] = key
    return result


def pay(api, key="k1", inquiry_id=None, user_id=None, role="CUSTOMER", **body):
    return api.client.post(
        "/payments",
        json={"inquiry_id": str(inquiry_id or api.h.inquiry.id), **body},
        headers=headers(user_id or api.h.customer_id, role, key),
    )


# ---------- POST /payments ----------
def test_pay_returns_completed_payment():
    api = make_api()

    response = pay(api)

    body = response.json()
    assert response.status_code == 201
    assert body["state"] == "Completed"
    assert body["channel"] == "DIRECT"
    assert Decimal(str(body["total_amount"])) == Decimal("352.50")
    assert body["message"] == "Payment completed successfully"


def test_repeating_the_same_key_returns_the_first_payment_once():
    api = make_api()

    first = pay(api, key="abc").json()
    second = pay(api, key="abc").json()

    assert second["id"] == first["id"]
    assert api.h.wallet.hold_calls == 1


def test_missing_idempotency_key_is_400():
    api = make_api()

    assert pay(api, key=None).status_code == 400


def test_same_key_with_another_inquiry_is_409():
    api = make_api()
    other = api.h.new_inquiry(Decimal("100.00"), Decimal("2.50"))
    pay(api, key="abc")

    assert pay(api, key="abc", inquiry_id=other.id).status_code == 409


def test_biller_timeout_returns_202_and_processing_message():
    api = make_api(billers=FakeBillers(raises=BillerTimeoutError()))

    response = pay(api)

    assert response.status_code == 202
    assert response.json()["state"] == "Unknown"
    assert "being processed" in response.json()["message"]


def test_rejected_payment_explains_the_reason():
    api = make_api(bill_amount=Decimal("4.00"))

    body = pay(api).json()

    assert body["state"] == "Rejected"
    assert "minimum" in body["rejection_reason"]


def test_agent_pays_on_behalf_of_customer():
    api = make_api()

    response = pay(
        api,
        user_id=uuid4(),
        role="AGENT",
        customer_id=str(api.h.customer_id),
    )

    assert response.status_code == 201
    assert response.json()["channel"] == "AGENT"


def test_agent_must_say_which_customer():
    api = make_api()

    assert pay(api, user_id=uuid4(), role="AGENT").status_code == 422


def test_support_cannot_create_payments():
    api = make_api()

    assert pay(api, role="SUPPORT").status_code == 403


def test_requests_without_login_are_401():
    api = make_api()

    response = api.client.post("/payments", json={"inquiry_id": str(uuid4())})

    assert response.status_code == 401


# ---------- GET endpoints ----------
def test_payment_details_include_full_history():
    api = make_api()
    reference = pay(api).json()["reference"]

    response = api.client.get(
        f"/payments/{reference}", headers=headers(api.h.customer_id, "CUSTOMER")
    )

    assert response.status_code == 200
    assert [h["to_state"] for h in response.json()["history"]] == [
        "Initiated",
        "FundsHeld",
        "SentToBiller",
        "Completed",
    ]


def test_other_customer_cannot_see_the_payment_but_support_can():
    api = make_api()
    reference = pay(api).json()["reference"]

    other = api.client.get(
        f"/payments/{reference}", headers=headers(uuid4(), "CUSTOMER")
    )
    support = api.client.get(
        f"/payments/{reference}", headers=headers(uuid4(), "SUPPORT")
    )

    assert other.status_code == 404
    assert support.status_code == 200


def test_unknown_reference_is_404():
    api = make_api()

    response = api.client.get("/payments/PL-NOPE", headers=headers(uuid4(), "SUPPORT"))

    assert response.status_code == 404


def test_customer_lists_own_payments():
    api = make_api()
    pay(api)

    response = api.client.get(
        "/payments", headers=headers(api.h.customer_id, "CUSTOMER")
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_limits_endpoint():
    api = make_api()

    response = api.client.get(
        "/payments/limits", headers=headers(uuid4(), "CUSTOMER")
    )

    assert response.status_code == 200
    assert Decimal(str(response.json()["max_amount"])) == Decimal("10000.00")


# ---------- refunds ----------
def completed_payment_id(api):
    return pay(api).json()["id"]


def test_refund_request_and_support_approval_flow():
    api = make_api()
    payment_id = completed_payment_id(api)
    customer = headers(api.h.customer_id, "CUSTOMER")
    support = headers(uuid4(), "SUPPORT")

    created = api.client.post(
        f"/payments/{payment_id}/refund-requests",
        json={"reason": "Paid the wrong meter"},
        headers=customer,
    )
    pending = api.client.get("/refund-requests", headers=support)
    decided = api.client.post(
        f"/refund-requests/{created.json()['id']}/decision",
        json={"approve": True},
        headers=support,
    )

    assert created.status_code == 201
    assert created.json()["status"] == "PENDING"
    assert len(pending.json()) == 1
    assert decided.status_code == 200
    assert decided.json()["status"] == "APPROVED"
    assert [str(p) for p in api.refund_wallet.refunded] == [payment_id]


def test_customer_cannot_decide_refunds():
    api = make_api()
    payment_id = completed_payment_id(api)
    customer = headers(api.h.customer_id, "CUSTOMER")
    created = api.client.post(
        f"/payments/{payment_id}/refund-requests",
        json={"reason": "Wrong meter"},
        headers=customer,
    )

    response = api.client.post(
        f"/refund-requests/{created.json()['id']}/decision",
        json={"approve": True},
        headers=customer,
    )

    assert response.status_code == 403


def test_blank_refund_reason_is_422():
    api = make_api()
    payment_id = completed_payment_id(api)

    response = api.client.post(
        f"/payments/{payment_id}/refund-requests",
        json={"reason": "   "},
        headers=headers(api.h.customer_id, "CUSTOMER"),
    )

    assert response.status_code == 422


def test_second_active_refund_request_is_409():
    api = make_api()
    payment_id = completed_payment_id(api)
    customer = headers(api.h.customer_id, "CUSTOMER")
    url = f"/payments/{payment_id}/refund-requests"
    api.client.post(url, json={"reason": "Wrong meter"}, headers=customer)

    response = api.client.post(url, json={"reason": "Again"}, headers=customer)

    assert response.status_code == 409