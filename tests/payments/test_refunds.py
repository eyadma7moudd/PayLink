from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from src.payments.lifecycle import new_payment
from src.payments.refunds.service import (
    DuplicateRefundRequestError,
    RefundAlreadyDecidedError,
    RefundNotAllowedError,
    RefundRequestNotFoundError,
    RefundService,
)
from src.payments.service import PaymentNotFoundError
from tests.payments.fakes import FakePaymentRepo, FakeRefundRepo, FakeRefundWallet

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


class Harness:
    def __init__(self):
        self.customer_id = uuid4()
        self.support_id = uuid4()
        self.payments = FakePaymentRepo()
        self.refunds = FakeRefundRepo()
        self.wallet = FakeRefundWallet()
        self.service = RefundService(
            payments=self.payments,
            refunds=self.refunds,
            wallet=self.wallet,
            clock=lambda: NOW,
        )

    def payment(self, state="Completed", customer_id=None):
        payment, _ = new_payment(
            reference=f"PL-{uuid4().hex[:8]}",
            customer_id=customer_id or self.customer_id,
            biller_service_id=uuid4(),
            bill_amount=Decimal("350.00"),
            fee_amount=Decimal("2.50"),
        )
        payment.state = state
        self.payments.add(payment)
        return payment

    def request(self, payment, reason="Paid the wrong meter"):
        return self.service.request_refund(self.customer_id, payment.id, reason)


# ---------- requesting ----------
def test_request_on_completed_payment_creates_pending_request():
    h = Harness()
    payment = h.payment()

    request = h.request(payment)

    assert request.status == "PENDING"
    assert request.payment_id == payment.id
    assert request.customer_id == h.customer_id
    assert request.reason == "Paid the wrong meter"
    assert request.requested_at == NOW
    assert h.refunds.items[request.id] is request


@pytest.mark.parametrize(
    "state", ["Initiated", "FundsHeld", "SentToBiller", "Unknown", "Failed", "Rejected", "Refunded"]
)
def test_only_completed_payments_can_be_refunded(state):
    h = Harness()

    with pytest.raises(RefundNotAllowedError):
        h.request(h.payment(state=state))


def test_customer_cannot_request_refund_for_someone_elses_payment():
    h = Harness()
    payment = h.payment(customer_id=uuid4())

    with pytest.raises(RefundNotAllowedError):
        h.request(payment)


def test_unknown_payment_raises_not_found():
    h = Harness()

    with pytest.raises(PaymentNotFoundError):
        h.service.request_refund(h.customer_id, uuid4(), "reason")


@pytest.mark.parametrize("reason", ["", "   ", "x" * 256])
def test_reason_is_required_and_limited_to_255(reason):
    h = Harness()

    with pytest.raises(ValueError):
        h.request(h.payment(), reason=reason)


def test_only_one_active_request_per_payment():
    h = Harness()
    payment = h.payment()
    h.request(payment)

    with pytest.raises(DuplicateRefundRequestError):
        h.request(payment)


def test_new_request_is_allowed_after_a_rejection():
    h = Harness()
    payment = h.payment()
    first = h.request(payment)
    h.service.decide(first.id, h.support_id, approve=False)

    second = h.request(payment, reason="Second try")

    assert second.status == "PENDING"


def test_no_new_request_after_an_approved_refund():
    h = Harness()
    payment = h.payment()
    first = h.request(payment)
    h.service.decide(first.id, h.support_id, approve=True)

    with pytest.raises(DuplicateRefundRequestError):
        h.request(payment)


# ---------- deciding ----------
def test_approval_refunds_through_wallet_once_and_keeps_payment_completed():
    h = Harness()
    payment = h.payment()
    request = h.request(payment)

    decided = h.service.decide(request.id, h.support_id, approve=True)

    assert decided.status == "APPROVED"
    assert decided.decided_by == h.support_id
    assert decided.decided_at == NOW
    assert h.wallet.refunded == [payment.id]
    assert payment.state == "Completed"


def test_rejection_does_not_refund():
    h = Harness()
    request = h.request(h.payment())

    decided = h.service.decide(request.id, h.support_id, approve=False)

    assert decided.status == "REJECTED"
    assert decided.decided_by == h.support_id
    assert h.wallet.refunded == []


def test_a_request_can_only_be_decided_once():
    h = Harness()
    request = h.request(h.payment())
    h.service.decide(request.id, h.support_id, approve=True)

    with pytest.raises(RefundAlreadyDecidedError):
        h.service.decide(request.id, h.support_id, approve=True)

    assert len(h.wallet.refunded) == 1


def test_deciding_unknown_request_raises():
    h = Harness()

    with pytest.raises(RefundRequestNotFoundError):
        h.service.decide(uuid4(), h.support_id, approve=True)