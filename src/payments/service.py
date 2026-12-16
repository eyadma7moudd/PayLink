from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from src.fraud.handlers import FraudContext, FraudResult, build_fraud_chain
from src.fraud.limits import FraudLimits
from src.models.payment import Payment
from src.payments.events import PaymentCompleted, PaymentFailed
from src.payments.idempotency import (
    DuplicateIdempotencyKeyError,
    IdempotencyService,
    hash_request,
)
from src.payments.lifecycle import apply_event, new_payment
from src.payments.ports import (
    AccountPort,
    BillerGateway,
    BillerPayRequest,
    BillerResult,
    BillerStatus,
    BillerTimeoutError,
    EventPublisher,
    InquiryPort,
    InsufficientFundsError,
    PaymentRepository,
    WalletPort,
)
from src.payments.states.base import PaymentStateName
from src.payments.states.events import PaymentEvent

CAIRO = ZoneInfo("Africa/Cairo")
# TODO: move to config (FR-13: re-query after 1, 5 and 15 minutes)
RETRY_DELAYS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))


class PaymentNotFoundError(Exception):
    pass


@dataclass(frozen=True)
class PayRequest:
    customer_id: UUID
    inquiry_id: UUID
    idempotency_key: str | None
    agent_id: UUID | None = None


def cairo_day_start(now: datetime) -> datetime:
    return now.astimezone(CAIRO).replace(hour=0, minute=0, second=0, microsecond=0)


def generate_reference(now: datetime) -> str:
    return f"PL-{now:%Y%m%d}-{uuid4().hex[:8].upper()}"


class PaymentService:
    def __init__(
        self,
        *,
        repository: PaymentRepository,
        idempotency: IdempotencyService,
        inquiries: InquiryPort,
        accounts: AccountPort,
        wallet: WalletPort,
        billers: BillerGateway,
        publisher: EventPublisher,
        fraud_chain=None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        limits_provider: Callable[[], FraudLimits] = FraudLimits,
        
        reference_factory: Callable[[datetime], str] = generate_reference,
    ):
        self._repo = repository
        self._idempotency = idempotency
        self._inquiries = inquiries
        self._accounts = accounts
        self._wallet = wallet
        self._billers = billers
        self._publisher = publisher
        self._fraud_chain = fraud_chain or build_fraud_chain()
        self._clock = clock
        self._limits_provider = limits_provider
        self._reference_factory = reference_factory

    # ------------------------------------------------------------------ pay
    def pay(self, request: PayRequest) -> Payment:
        now = self._clock()

        request_hash = hash_request(
            {"inquiry_id": request.inquiry_id, "agent_id": request.agent_id}
        )
        existing_id = self._idempotency.check(
            request.customer_id, request.idempotency_key, request_hash, now
        )
        if existing_id is not None:
            return self._repo.get(existing_id)

        inquiry = self._inquiries.get_valid_inquiry(
            request.inquiry_id, request.customer_id, now
        )

        payment, history = new_payment(
            reference=self._reference_factory(now),
            customer_id=request.customer_id,
            biller_service_id=inquiry.biller_service_id,
            bill_amount=inquiry.bill_amount,
            fee_amount=inquiry.fee_amount,
            agent_id=request.agent_id,
            inquiry_id=inquiry.id,
        )
        payment.created_at = now
        payment.updated_at = now

        # fraud context is built BEFORE the payment is stored, so it never counts itself
        verdict = self._run_fraud_checks(payment, now)

        self._repo.add(payment)
        self._repo.add_history(history)
        try:
            self._idempotency.record(
                request.customer_id,
                request.idempotency_key,
                request_hash,
                payment.id,
                now,
            )
        except DuplicateIdempotencyKeyError:
            # a simultaneous twin won the race: drop our copy and return its payment
            self._repo.rollback()
            existing_id = self._idempotency.check(
                request.customer_id, request.idempotency_key, request_hash, now
            )
            if existing_id is None:
                raise
            return self._repo.get(existing_id)

        if not verdict.allowed:
            if verdict.block_until is not None:
                self._accounts.block_until(request.customer_id, verdict.block_until)
            self._reject(payment, PaymentEvent.FRAUD_FAILED, verdict.reason)
            self._repo.commit()
            return payment

        try:
            self._wallet.hold_funds(payment.customer_id, payment.id, payment.total_amount)
        except InsufficientFundsError:
            self._reject(
                payment, PaymentEvent.INSUFFICIENT_FUNDS, "Insufficient wallet balance"
            )
            self._repo.commit()
            return payment

        self._transition(payment, PaymentEvent.FRAUD_PASSED)
        self._transition(payment, PaymentEvent.REQUEST_SENT)
        # persist SentToBiller BEFORE the slow network call (crash safety, no open transaction)
        self._repo.commit()

        try:
            result = self._billers.pay(
                BillerPayRequest(
                    reference=payment.reference,
                    biller_service_id=payment.biller_service_id,
                    amount=payment.bill_amount,
                    input_values=inquiry.input_values,
                )
            )
        except BillerTimeoutError:
            result = BillerResult(BillerStatus.TIMEOUT)

        self._apply_result(payment, result, now)
        self._repo.commit()
        return payment

    # ------------------------------------------- callbacks / retries entry point
    def handle_biller_result(self, reference: str, result: BillerResult) -> bool:
        """Returns True if the result changed the payment, False if it was ignored."""
        payment = self._repo.get_by_reference(reference)
        if payment is None:
            raise PaymentNotFoundError(reference)

        applied = self._apply_result(payment, result, self._clock())
        self._repo.commit()
        return applied

        # ---------------------------------------------------------------- retries
    def process_due_retries(self) -> int:
        """Called periodically by a worker. Returns how many payments were processed."""
        now = self._clock()
        due = self._repo.due_for_retry(now)
        for payment in due:
            self._retry(payment, now)
        self._repo.commit()
        return len(due)

    def _retry(self, payment: Payment, now: datetime) -> None:
        if payment.state != PaymentStateName.UNKNOWN.value:
            return

        try:
            result = self._billers.query_status(
                payment.biller_service_id, payment.reference
            )
        except BillerTimeoutError:
            result = BillerResult(BillerStatus.TIMEOUT)

        if self._apply_result(payment, result, now):
            return  # biller confirmed or refused: payment is resolved

        payment.retry_count += 1
        if payment.retry_count < len(RETRY_DELAYS):
            payment.next_retry_at = now + RETRY_DELAYS[payment.retry_count]
        else:
            # retries exhausted: stay Unknown, wait for reconciliation, NEVER auto-refund
            payment.next_retry_at = None

    # ------------------------------------------------------------- internals
    def _run_fraud_checks(self, payment: Payment, now: datetime) -> FraudResult:
        account = self._accounts.get_account(payment.customer_id)
        limits = self._limits_provider()
        context = FraudContext(
            customer_id=payment.customer_id,
            bill_amount=payment.bill_amount,
            total_amount=payment.total_amount,
            daily_total=self._repo.daily_total(
                payment.customer_id, cairo_day_start(now)
            ),
            verification_level=account.verification_level,
            recent_attempts=self._repo.recent_attempts(
                payment.customer_id, now - timedelta(seconds=limits.velocity_window_seconds)
            ),
            blocked_until=account.blocked_until,
            current_time=now,
            limits=limits,
        )
        return self._fraud_chain.handle(context)

    def _transition(self, payment: Payment, event: PaymentEvent) -> None:
        self._repo.add_history(apply_event(payment, event))

    def _reject(self, payment: Payment, event: PaymentEvent, reason: str | None) -> None:
        payment.rejection_reason = reason
        self._transition(payment, event)

    def _apply_result(
        self, payment: Payment, result: BillerResult, now: datetime
    ) -> bool:
        state = PaymentStateName(payment.state)
        if state not in (PaymentStateName.SENT_TO_BILLER, PaymentStateName.UNKNOWN):
            return False  # already final (duplicate callback, late retry, ...)

        if result.biller_reference:
            payment.biller_reference = result.biller_reference

        if result.status is BillerStatus.CONFIRMED:
            self._transition(payment, PaymentEvent.BILLER_CONFIRMED)
            self._wallet.capture_hold(payment.id, payment.fee_amount, payment.agent_id)
            payment.next_retry_at = None
            self._publisher.publish(PaymentCompleted(**self._outcome_fields(payment, now)))
            return True

        if result.status is BillerStatus.REFUSED:
            payment.rejection_reason = result.reason  # failure reason (shown in the SMS)
            self._transition(payment, PaymentEvent.BILLER_REFUSED)
            self._wallet.release_hold(payment.id)
            self._transition(payment, PaymentEvent.HOLD_RELEASED)
            payment.next_retry_at = None
            self._publisher.publish(
                PaymentFailed(**self._outcome_fields(payment, now), reason=result.reason)
            )
            return True

        if (
            result.status is BillerStatus.TIMEOUT
            and state is PaymentStateName.SENT_TO_BILLER
        ):
            self._transition(payment, PaymentEvent.BILLER_TIMEOUT)
            payment.retry_count = 0
            payment.next_retry_at = now + RETRY_DELAYS[0]
            return True

        return False  # ACCEPTED, or still no answer while already Unknown

    @staticmethod
    def _outcome_fields(payment: Payment, now: datetime) -> dict:
        return {
            "payment_id": payment.id,
            "reference": payment.reference,
            "customer_id": payment.customer_id,
            "agent_id": payment.agent_id,
            "biller_service_id": payment.biller_service_id,
            "bill_amount": payment.bill_amount,
            "fee_amount": payment.fee_amount,
            "total_amount": payment.total_amount,
            "occurred_at": now,
        }