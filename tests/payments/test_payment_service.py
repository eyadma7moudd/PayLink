from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from src.payments.events import PaymentCompleted, PaymentFailed
from src.payments.idempotency import (
    IdempotencyConflictError,
    IdempotencyService,
    MissingIdempotencyKeyError,
)
from src.payments.lifecycle import new_payment
from src.payments.ports import (
    BillerResult,
    BillerStatus,
    BillerTimeoutError,
    InquiryInfo,
)
from src.payments.service import (
    PaymentNotFoundError,
    PaymentService,
    PayRequest,
    cairo_day_start,
)
from tests.payments.fakes import (
    FakeAccounts,
    FakeBillers,
    FakeInquiries,
    FakePaymentRepo,
    FakePublisher,
    FakeWallet,
    InMemoryIdempotencyRepo,
)

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


class Harness:
    def __init__(
        self,
        *,
        balance=Decimal("1000.00"),
        billers=None,
        verification_level="Basic",
        bill_amount=Decimal("350.00"),
        fee_amount=Decimal("2.50"),
    ):
        self.customer_id = uuid4()
        self.repo = FakePaymentRepo()
        self.wallet = FakeWallet(balance)
        self.billers = billers or FakeBillers()
        self.accounts = FakeAccounts(verification_level)
        self.inquiries = FakeInquiries()
        self.publisher = FakePublisher()
        self.inquiry = self.new_inquiry(bill_amount, fee_amount)
        self.now = NOW
        self.service = PaymentService(
            repository=self.repo,
            idempotency=IdempotencyService(InMemoryIdempotencyRepo()),
            inquiries=self.inquiries,
            accounts=self.accounts,
            wallet=self.wallet,
            billers=self.billers,
            publisher=self.publisher,
            clock=lambda: self.now,
        )

    def new_inquiry(self, bill_amount, fee_amount):
        inquiry = InquiryInfo(
            id=uuid4(),
            biller_service_id=uuid4(),
            bill_amount=bill_amount,
            fee_amount=fee_amount,
            input_values={"meter_number": "123456"},
        )
        self.inquiries.add(inquiry)
        return inquiry

    def pay(self, key="key-1", inquiry=None, agent_id=None):
        return self.service.pay(
            PayRequest(
                customer_id=self.customer_id,
                inquiry_id=(inquiry or self.inquiry).id,
                idempotency_key=key,
                agent_id=agent_id,
            )
        )

    def seed_payment(self, *, bill_amount, state, age):
        payment, _ = new_payment(
            reference=f"PL-SEED-{uuid4().hex[:8]}",
            customer_id=self.customer_id,
            biller_service_id=uuid4(),
            bill_amount=bill_amount,
            fee_amount=Decimal("2.50"),
        )
        payment.state = state
        payment.created_at = NOW - age
        self.repo.add(payment)
        return payment


# ---------- happy path ----------
def test_successful_payment_completes_and_captures_hold():
    h = Harness()

    payment = h.pay()

    assert payment.state == "Completed"
    assert payment.biller_reference == "B-1"
    assert h.wallet.held == {payment.id: Decimal("352.50")}
    assert h.wallet.captured == [payment.id]
    assert h.billers.requests[0].amount == Decimal("350.00")  # bill only, no fee
    assert h.billers.requests[0].input_values == {"meter_number": "123456"}
    assert [type(e) for e in h.publisher.events] == [PaymentCompleted]
    assert h.repo.states_of(payment.id) == [
        "Initiated",
        "FundsHeld",
        "SentToBiller",
        "Completed",
    ]


# ---------- hard case #1 + idempotency rules ----------
def test_duplicate_request_returns_first_payment_and_charges_once():
    h = Harness()

    first = h.pay(key="abc")
    second = h.pay(key="abc")

    assert second.id == first.id
    assert len(h.repo.payments) == 1
    assert h.wallet.hold_calls == 1
    assert len(h.billers.requests) == 1
    assert len(h.publisher.events) == 1


def test_same_key_with_different_inquiry_is_conflict():
    h = Harness()
    other = h.new_inquiry(Decimal("100.00"), Decimal("2.50"))
    h.pay(key="abc")

    with pytest.raises(IdempotencyConflictError):
        h.pay(key="abc", inquiry=other)


def test_missing_key_is_rejected_and_nothing_is_created():
    h = Harness()

    with pytest.raises(MissingIdempotencyKeyError):
        h.pay(key=None)

    assert h.repo.payments == {}


# ---------- fraud checks ----------
def test_amount_below_minimum_is_rejected_without_hold():
    h = Harness(bill_amount=Decimal("4.00"))

    payment = h.pay()

    assert payment.state == "Rejected"
    assert "minimum" in payment.rejection_reason
    assert h.wallet.hold_calls == 0
    assert h.billers.requests == []


def test_daily_limit_exceeded_is_rejected():
    h = Harness()
    h.seed_payment(
        bill_amount=Decimal("4897.50"), state="Completed", age=timedelta(hours=1)
    )  # total 4900.00 today

    payment = h.pay()  # +352.50 > 5000 (Basic)

    assert payment.state == "Rejected"
    assert "Daily" in payment.rejection_reason
    assert h.wallet.hold_calls == 0


def test_velocity_rejects_sixth_attempt_and_blocks_account():
    h = Harness()
    for _ in range(5):
        h.seed_payment(
            bill_amount=Decimal("10.00"), state="Completed", age=timedelta(seconds=10)
        )

    payment = h.pay()

    assert payment.state == "Rejected"
    assert "Too many" in payment.rejection_reason
    assert h.accounts.block_calls == [(h.customer_id, NOW + timedelta(minutes=10))]
    assert h.wallet.hold_calls == 0


def test_insufficient_funds_rejects_without_calling_biller():
    h = Harness(balance=Decimal("100.00"))

    payment = h.pay()

    assert payment.state == "Rejected"
    assert payment.rejection_reason == "Insufficient wallet balance"
    assert h.billers.requests == []
    assert h.repo.states_of(payment.id) == ["Initiated", "Rejected"]


# ---------- hard case #3 ----------
def test_hard_case_3_biller_refusal_releases_hold_with_clear_reason():
    refused = BillerResult(BillerStatus.REFUSED, reason="Meter number not found")
    h = Harness(billers=FakeBillers(result=refused))

    payment = h.pay()

    assert payment.state == "Refunded"
    assert payment.rejection_reason == "Meter number not found"
    assert h.wallet.released == [payment.id]
    assert h.wallet.captured == []
    assert [type(e) for e in h.publisher.events] == [PaymentFailed]
    assert h.publisher.events[0].reason == "Meter number not found"
    assert h.repo.states_of(payment.id) == [
        "Initiated",
        "FundsHeld",
        "SentToBiller",
        "Failed",
        "Refunded",
    ]


# ---------- hard case #2 ----------
def test_biller_timeout_makes_payment_unknown_and_keeps_money_held():
    h = Harness(billers=FakeBillers(raises=BillerTimeoutError()))

    payment = h.pay()

    assert payment.state == "Unknown"
    assert payment.id in h.wallet.held
    assert h.wallet.released == []
    assert h.wallet.captured == []
    assert h.publisher.events == []  # no definitive notification for Unknown
    assert payment.retry_count == 0
    assert payment.next_retry_at == NOW + timedelta(minutes=1)


def test_async_biller_acceptance_leaves_payment_sent_to_biller():
    accepted = BillerResult(BillerStatus.ACCEPTED, biller_reference="TU-1")
    h = Harness(billers=FakeBillers(result=accepted))

    payment = h.pay()

    assert payment.state == "SentToBiller"
    assert payment.biller_reference == "TU-1"
    assert h.wallet.captured == []
    assert h.publisher.events == []


# ---------- callbacks / late results (used by M3's endpoint) ----------
def test_late_confirmation_completes_unknown_payment():
    h = Harness(billers=FakeBillers(raises=BillerTimeoutError()))
    payment = h.pay()

    applied = h.service.handle_biller_result(
        payment.reference, BillerResult(BillerStatus.CONFIRMED, biller_reference="B-9")
    )

    assert applied is True
    assert payment.state == "Completed"
    assert h.wallet.captured == [payment.id]
    assert [type(e) for e in h.publisher.events] == [PaymentCompleted]


# ---------- hard case #6 payment transition ----------
def test_hard_case_6_duplicate_callback_completes_payment_once():
    accepted = BillerResult(BillerStatus.ACCEPTED, biller_reference="TU-1")
    h = Harness(billers=FakeBillers(result=accepted))
    payment = h.pay()
    success = BillerResult(BillerStatus.CONFIRMED)

    first = h.service.handle_biller_result(payment.reference, success)
    second = h.service.handle_biller_result(payment.reference, success)

    assert (first, second) == (True, False)
    assert h.wallet.captured == [payment.id]
    assert len(h.publisher.events) == 1


def test_failed_callback_releases_hold():
    accepted = BillerResult(BillerStatus.ACCEPTED, biller_reference="TU-1")
    h = Harness(billers=FakeBillers(result=accepted))
    payment = h.pay()

    h.service.handle_biller_result(
        payment.reference, BillerResult(BillerStatus.REFUSED, reason="Number invalid")
    )

    assert payment.state == "Refunded"
    assert h.wallet.released == [payment.id]


def test_callback_for_unknown_reference_raises():
    h = Harness()

    with pytest.raises(PaymentNotFoundError):
        h.service.handle_biller_result("PL-NOPE", BillerResult(BillerStatus.CONFIRMED))


# ---------- helpers ----------
def test_cairo_day_starts_at_local_midnight():
    # 22:30 UTC on Dec 10 is already Dec 11 00:30 in Cairo (UTC+2)
    now = datetime(2026, 12, 10, 22, 30, tzinfo=UTC)

    assert cairo_day_start(now) == datetime(2026, 12, 10, 22, 0, tzinfo=UTC)

# ---------- retries for Unknown payments (FR-13) ----------
def unknown_payment(**billers_kwargs):
    h = Harness(billers=FakeBillers(raises=BillerTimeoutError(), **billers_kwargs))
    payment = h.pay()
    assert payment.state == "Unknown"
    return h, payment


def test_retry_confirms_unknown_payment():
    h, payment = unknown_payment(
        status_result=BillerResult(BillerStatus.CONFIRMED, biller_reference="B-7")
    )
    h.now = NOW + timedelta(minutes=1)

    assert h.service.process_due_retries() == 1

    assert payment.state == "Completed"
    assert payment.biller_reference == "B-7"
    assert h.wallet.captured == [payment.id]
    assert [type(e) for e in h.publisher.events] == [PaymentCompleted]
    assert payment.next_retry_at is None


def test_retry_is_not_run_before_it_is_due():
    h, payment = unknown_payment(
        status_result=BillerResult(BillerStatus.CONFIRMED)
    )
    h.now = NOW + timedelta(seconds=59)

    assert h.service.process_due_retries() == 0

    assert h.billers.status_calls == 0
    assert payment.state == "Unknown"


def test_retry_refusal_releases_hold_and_refunds():
    h, payment = unknown_payment(
        status_result=BillerResult(BillerStatus.REFUSED, reason="No payment found")
    )
    h.now = NOW + timedelta(minutes=1)

    h.service.process_due_retries()

    assert payment.state == "Refunded"
    assert h.wallet.released == [payment.id]
    assert [type(e) for e in h.publisher.events] == [PaymentFailed]


def test_retry_without_answer_schedules_next_attempt():
    h, payment = unknown_payment(status_result=BillerResult(BillerStatus.TIMEOUT))
    h.now = NOW + timedelta(minutes=1)

    h.service.process_due_retries()

    assert payment.state == "Unknown"
    assert payment.retry_count == 1
    assert payment.next_retry_at == h.now + timedelta(minutes=5)


def test_retry_timeout_exception_counts_as_no_answer():
    h, payment = unknown_payment(status_raises=BillerTimeoutError())
    h.now = NOW + timedelta(minutes=1)

    h.service.process_due_retries()

    assert payment.state == "Unknown"
    assert payment.retry_count == 1


def test_after_three_retries_payment_stays_unknown_and_is_never_refunded():
    h, payment = unknown_payment(status_result=BillerResult(BillerStatus.TIMEOUT))

    for minutes in (1, 6, 21):  # +1m, +5m, +15m after the previous attempt
        h.now = NOW + timedelta(minutes=minutes)
        assert h.service.process_due_retries() == 1

    assert payment.state == "Unknown"
    assert payment.retry_count == 3
    assert payment.next_retry_at is None
    assert payment.id in h.wallet.held
    assert h.wallet.released == []

    h.now = NOW + timedelta(days=1)
    assert h.service.process_due_retries() == 0
    assert h.billers.status_calls == 3
