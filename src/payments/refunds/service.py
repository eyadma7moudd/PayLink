from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID, uuid4

from src.models.refund_request import RefundRequest
from src.payments.service import PaymentNotFoundError
from src.payments.states.base import PaymentStateName

ACTIVE_REFUND_STATUSES = frozenset({"PENDING", "APPROVED"})

class RefundNotAllowedError(Exception):
    pass


class DuplicateRefundRequestError(Exception):
    pass


class RefundRequestNotFoundError(Exception):
    pass


class RefundAlreadyDecidedError(Exception):
    pass


class RefundRepository(Protocol):
    def add(self, request: RefundRequest) -> None: ...

    def get_for_update(self, request_id: UUID) -> RefundRequest | None:
        """Real implementation: SELECT ... FOR UPDATE (two supports can't decide at once)."""
        ...

    def list_for_payment(self, payment_id: UUID) -> list[RefundRequest]: ...

    def commit(self) -> None: ...

    def list_pending(self, limit: int, offset: int) -> list[RefundRequest]: ...


class RefundService:
    def __init__(
        self,
        *,
        payments,
        refunds: RefundRepository,
        wallet,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._payments = payments
        self._refunds = refunds
        self._wallet = wallet
        self._clock = clock


    def request_refund(
        self, customer_id: UUID, payment_id: UUID, reason: str
    ) -> RefundRequest:
        reason = (reason or "").strip()
        if not reason or len(reason) > 255:
            raise ValueError("Refund reason is required (max 255 characters)")

        payment = self._payments.get(payment_id)
        if payment is None:
            raise PaymentNotFoundError(str(payment_id))

        if (
            payment.customer_id != customer_id
            or payment.state != PaymentStateName.COMPLETED.value
        ):
            raise RefundNotAllowedError(
                "Only a completed payment of the same customer can be refunded"
            )

        if any(
            r.status in ACTIVE_REFUND_STATUSES
            for r in self._refunds.list_for_payment(payment_id)
        ):
            raise DuplicateRefundRequestError(
                "This payment already has an active or approved refund request"
            )

        request = RefundRequest(
            id=uuid4(),
            payment_id=payment_id,
            customer_id=customer_id,
            reason=reason,
            status="PENDING",
            requested_at=self._clock(),
        )
        self._refunds.add(request)
        self._refunds.commit()
        return request

    def decide(
        self, request_id: UUID, decided_by: UUID, approve: bool
    ) -> RefundRequest:
        request = self._refunds.get_for_update(request_id)
        if request is None:
            raise RefundRequestNotFoundError(str(request_id))

        if request.status != "PENDING":
            raise RefundAlreadyDecidedError(f"Request is already {request.status}")

        request.status = "APPROVED" if approve else "REJECTED"
        request.decided_by = decided_by
        request.decided_at = self._clock()

        if approve:
            self._wallet.refund_completed(request.payment_id)

        # one commit: status change + wallet reversal succeed or fail together
        self._refunds.commit()
        return request

    def list_pending(self, limit: int, offset: int) -> list[RefundRequest]:
        return self._refunds.list_pending(limit, offset)