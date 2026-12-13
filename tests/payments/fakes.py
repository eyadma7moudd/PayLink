from decimal import Decimal
from uuid import UUID

from src.models.payment import Payment
from src.models.payment_state_history import PaymentStateHistory
from src.models.refund_request import RefundRequest
from src.payments.idempotency import IdempotencyRecord
from src.payments.ports import (
    AccountInfo,
    BillerPayRequest,
    BillerResult,
    BillerStatus,
    InquiryInfo,
    InquiryNotFoundError,
    InsufficientFundsError,
)

COUNTED_STATES = {"Completed", "FundsHeld", "SentToBiller", "Unknown"}


class InMemoryIdempotencyRepo:
    def __init__(self):
        self.items: dict[tuple, IdempotencyRecord] = {}

    def get(self, customer_id, idem_key):
        return self.items.get((customer_id, idem_key))

    def save(self, record):
        self.items[(record.customer_id, record.idem_key)] = record


class FakePaymentRepo:
    def __init__(self):
        self.payments: dict[UUID, Payment] = {}
        self.history: list[PaymentStateHistory] = []
        self.commits = 0

    def add(self, payment):
        self.payments[payment.id] = payment

    def add_history(self, entry):
        self.history.append(entry)

    def get(self, payment_id):
        return self.payments.get(payment_id)

    def get_by_reference(self, reference):
        return next(
            (p for p in self.payments.values() if p.reference == reference), None
        )

    def daily_total(self, customer_id, day_start):
        return sum(
            (
                p.total_amount
                for p in self.payments.values()
                if p.customer_id == customer_id
                and p.state in COUNTED_STATES
                and p.created_at >= day_start
            ),
            Decimal("0.00"),
        )

    def recent_attempts(self, customer_id, since):
        return sum(
            1
            for p in self.payments.values()
            if p.customer_id == customer_id and p.created_at >= since
        )

    def commit(self):
        self.commits += 1

    def states_of(self, payment_id):
        return [h.to_state for h in self.history if h.payment_id == payment_id]

    def due_for_retry(self, now):
        return [
            p
            for p in self.payments.values()
            if p.state == "Unknown"
            and p.next_retry_at is not None
            and p.next_retry_at <= now
        ]
    
    def get_history(self, payment_id):
        return [h for h in self.history if h.payment_id == payment_id]

    def list_for_customer(self, customer_id, limit, offset):
        items = [p for p in self.payments.values() if p.customer_id == customer_id]
        return items[::-1][offset : offset + limit]

class FakeWallet:
    def __init__(self, balance=Decimal("1000.00")):
        self.balance = balance
        self.held: dict[UUID, Decimal] = {}
        self.captured: list[UUID] = []
        self.released: list[UUID] = []
        self.hold_calls = 0

    def hold_funds(self, customer_id, payment_id, amount):
        self.hold_calls += 1
        if amount > self.balance:
            raise InsufficientFundsError()
        self.balance -= amount
        self.held[payment_id] = amount

    def capture_hold(self, payment_id, fee_amount, agent_id):
        self.captured.append(payment_id)

    def release_hold(self, payment_id):
        self.released.append(payment_id)
        self.balance += self.held.pop(payment_id)


class FakeBillers:
    def __init__(self, result=None, raises=None, status_result=None, status_raises=None):
        self.result = result or BillerResult(
            BillerStatus.CONFIRMED, biller_reference="B-1"
        )
        self.raises = raises
        self.status_result = status_result
        self.status_raises = status_raises
        self.requests: list[BillerPayRequest] = []
        self.status_calls = 0

    def pay(self, request):
        self.requests.append(request)
        if self.raises:
            raise self.raises
        return self.result

    def query_status(self, biller_service_id, reference):
        self.status_calls += 1
        if self.status_raises:
            raise self.status_raises
        return self.status_result or self.result

class FakeAccounts:
    def __init__(self, verification_level="Basic", blocked_until=None):
        self.verification_level = verification_level
        self.blocked_until = blocked_until
        self.block_calls: list[tuple] = []

    def get_account(self, customer_id):
        return AccountInfo(self.verification_level, self.blocked_until)

    def block_until(self, customer_id, until):
        self.block_calls.append((customer_id, until))


class FakeInquiries:
    def __init__(self):
        self.items: dict[UUID, InquiryInfo] = {}

    def add(self, inquiry):
        self.items[inquiry.id] = inquiry

    def get_valid_inquiry(self, inquiry_id, customer_id, now):
        if inquiry_id not in self.items:
            raise InquiryNotFoundError()
        return self.items[inquiry_id]


class FakePublisher:
    def __init__(self):
        self.events: list[object] = []

    def publish(self, event):
        self.events.append(event)

class FakeRefundRepo:
    def __init__(self):
        self.items: dict[UUID, RefundRequest] = {}
        self.commits = 0

    def add(self, request):
        self.items[request.id] = request

    def get_for_update(self, request_id):
        return self.items.get(request_id)

    def list_for_payment(self, payment_id):
        return [r for r in self.items.values() if r.payment_id == payment_id]

    def commit(self):
        self.commits += 1

    def list_pending(self, limit, offset):
        pending = [r for r in self.items.values() if r.status == "PENDING"]
        return pending[offset : offset + limit]

class FakeRefundWallet:
    def __init__(self):
        self.refunded: list[UUID] = []

    def refund_completed(self, payment_id):
        self.refunded.append(payment_id)