"""Read-only payment query interface for the Reconciliation module."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Protocol
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.biller_service import BillerService
from src.models.payment import Payment

CAIRO = ZoneInfo("Africa/Cairo")


@dataclass(frozen=True)
class SettlementPaymentRecord:
    payment_id: UUID
    reference: str
    biller_reference: str | None
    bill_amount: Decimal
    state: str
    created_at: datetime


class SettlementPaymentReader(Protocol):
    def list_for_biller_and_date(
        self, biller_id: UUID, target_date: date
    ) -> list[SettlementPaymentRecord]: ...

    def get_by_biller_reference(
        self, biller_reference: str
    ) -> SettlementPaymentRecord | None: ...


class SqlSettlementPaymentReader:
    """Public query adapter so Reconciliation does not import Payment internals directly."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def list_for_biller_and_date(
        self, biller_id: UUID, target_date: date
    ) -> list[SettlementPaymentRecord]:
        start_at = datetime.combine(target_date, time.min, tzinfo=CAIRO).astimezone(UTC)
        end_at = (
            datetime.combine(target_date, time.min, tzinfo=CAIRO) + timedelta(days=1)
        ).astimezone(UTC)

        rows = self._db.scalars(
            select(Payment)
            .join(BillerService, BillerService.id == Payment.biller_service_id)
            .where(
                BillerService.biller_id == biller_id,
                Payment.created_at >= start_at,
                Payment.created_at < end_at,
            )
            .order_by(Payment.created_at)
        )
        return [
            SettlementPaymentRecord(
                payment_id=p.id,
                reference=p.reference,
                biller_reference=p.biller_reference,
                bill_amount=p.bill_amount,
                state=p.state,
                created_at=p.created_at,
            )
            for p in rows
        ]

    def get_by_biller_reference(
        self, biller_reference: str
    ) -> SettlementPaymentRecord | None:
        p = self._db.scalar(
            select(Payment).where(Payment.biller_reference == biller_reference)
        )
        if p is None:
            return None
        return SettlementPaymentRecord(
            payment_id=p.id,
            reference=p.reference,
            biller_reference=p.biller_reference,
            bill_amount=p.bill_amount,
            state=p.state,
            created_at=p.created_at,
        )
