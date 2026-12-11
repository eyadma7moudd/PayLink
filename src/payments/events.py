from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True)
class PaymentOutcome:
    payment_id: UUID
    reference: str
    customer_id: UUID
    agent_id: UUID | None
    biller_service_id: UUID
    bill_amount: Decimal
    fee_amount: Decimal
    total_amount: Decimal
    occurred_at: datetime


@dataclass(frozen=True)
class PaymentCompleted(PaymentOutcome):
    pass


@dataclass(frozen=True)
class PaymentFailed(PaymentOutcome):
    reason: str | None = None