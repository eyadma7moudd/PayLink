from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.models.idempotency_key import IdempotencyKey
from src.models.payment import Payment
from src.models.payment_state_history import PaymentStateHistory
from src.models.refund_request import RefundRequest
from src.payments.idempotency import DuplicateIdempotencyKeyError, IdempotencyRecord

COUNTED_STATES = ("Completed", "FundsHeld", "SentToBiller", "Unknown")


class SqlPaymentRepository:
    def __init__(self, db: Session):
        self._db = db

    def add(self, payment: Payment) -> None:
        self._db.add(payment)
        self._db.flush()  # holds and idempotency keys point at this row

    def add_history(self, entry: PaymentStateHistory) -> None:
        self._db.add(entry)

    def get(self, payment_id: UUID) -> Payment | None:
        return self._db.get(Payment, payment_id)

    def get_by_reference(self, reference: str) -> Payment | None:
        return self._db.scalar(select(Payment).where(Payment.reference == reference))

    def daily_total(self, customer_id: UUID, day_start: datetime) -> Decimal:
        total = self._db.scalar(
            select(func.coalesce(func.sum(Payment.total_amount), 0)).where(
                Payment.customer_id == customer_id,
                Payment.state.in_(COUNTED_STATES),
                Payment.created_at >= day_start,
            )
        )
        return Decimal(total)

    def recent_attempts(self, customer_id: UUID, since: datetime) -> int:
        return (
            self._db.scalar(
                select(func.count())
                .select_from(Payment)
                .where(Payment.customer_id == customer_id, Payment.created_at >= since)
            )
            or 0
        )

    def due_for_retry(self, now: datetime) -> list[Payment]:
        return list(
            self._db.scalars(
                select(Payment)
                .where(
                    Payment.state == "Unknown",
                    Payment.next_retry_at.is_not(None),
                    Payment.next_retry_at <= now,
                )
                .with_for_update(skip_locked=True)
            )
        )

    def get_history(self, payment_id: UUID) -> list[PaymentStateHistory]:
        return list(
            self._db.scalars(
                select(PaymentStateHistory)
                .where(PaymentStateHistory.payment_id == payment_id)
                .order_by(PaymentStateHistory.changed_at)
            )
        )

    def list_for_customer(
        self, customer_id: UUID, limit: int, offset: int
    ) -> list[Payment]:
        return list(
            self._db.scalars(
                select(Payment)
                .where(Payment.customer_id == customer_id)
                .order_by(Payment.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )

    def commit(self) -> None:
        self._db.commit()

    def rollback(self) -> None:
        self._db.rollback()

class SqlIdempotencyRepository:
    def __init__(self, db: Session):
        self._db = db

    def get(self, customer_id: UUID, idem_key: str) -> IdempotencyRecord | None:
        row = self._db.scalar(
            select(IdempotencyKey).where(
                IdempotencyKey.customer_id == customer_id,
                IdempotencyKey.idem_key == idem_key,
            )
        )
        if row is None:
            return None
        return IdempotencyRecord(
            customer_id=row.customer_id,
            idem_key=row.idem_key,
            request_hash=row.request_hash,
            payment_id=row.payment_id,
            expires_at=row.expires_at,
        )

    def save(self, record: IdempotencyRecord) -> None:
        # replaces an expired key; two simultaneous requests hit the UNIQUE constraint
        self._db.execute(
            delete(IdempotencyKey).where(
                IdempotencyKey.customer_id == record.customer_id,
                IdempotencyKey.idem_key == record.idem_key,
            )
        )
        self._db.add(
            IdempotencyKey(
                customer_id=record.customer_id,
                payment_id=record.payment_id,
                idem_key=record.idem_key,
                request_hash=record.request_hash,
                expires_at=record.expires_at,
            )
        )
        
        try:
            self._db.flush()
        except IntegrityError as error:
            if "uq_idem_customer_key" not in str(error.orig):
                raise
            raise DuplicateIdempotencyKeyError from error


class SqlRefundRepository:
    def __init__(self, db: Session):
        self._db = db

    def add(self, request: RefundRequest) -> None:
        self._db.add(request)
        self._db.flush()

    def get_for_update(self, request_id: UUID) -> RefundRequest | None:
        return self._db.scalar(
            select(RefundRequest)
            .where(RefundRequest.id == request_id)
            .with_for_update()
        )

    def list_for_payment(self, payment_id: UUID) -> list[RefundRequest]:
        return list(
            self._db.scalars(
                select(RefundRequest).where(RefundRequest.payment_id == payment_id)
            )
        )

    def list_pending(self, limit: int, offset: int) -> list[RefundRequest]:
        return list(
            self._db.scalars(
                select(RefundRequest)
                .where(RefundRequest.status == "PENDING")
                .order_by(RefundRequest.requested_at)
                .limit(limit)
                .offset(offset)
            )
        )

    def commit(self) -> None:
        self._db.commit()