from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from src.models.payment import Payment
from src.models.payment_state_history import PaymentStateHistory

Reason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]


class CreatePaymentBody(BaseModel):
    inquiry_id: UUID
    customer_id: UUID | None = None  # only when an agent pays for a customer


class PaymentOut(BaseModel):
    id: UUID
    reference: str
    state: str
    bill_amount: Decimal
    fee_amount: Decimal
    total_amount: Decimal
    channel: str
    message: str
    rejection_reason: str | None
    created_at: datetime | None


class HistoryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_state: str | None
    to_state: str
    event: str
    changed_at: datetime | None


class PaymentDetailOut(PaymentOut):
    history: list[HistoryItemOut]


class RefundRequestBody(BaseModel):
    reason: Reason


class DecisionBody(BaseModel):
    approve: bool


class RefundRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    payment_id: UUID
    customer_id: UUID
    reason: str
    status: str
    requested_at: datetime | None
    decided_by: UUID | None
    decided_at: datetime | None


class LimitsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    min_amount: Decimal
    max_amount: Decimal
    basic_daily_limit: Decimal
    verified_daily_limit: Decimal


def customer_message(payment: Payment) -> str:
    if payment.state == "Completed":
        return "Payment completed successfully"
    if payment.state == "Rejected":
        return payment.rejection_reason or "Payment was rejected"
    if payment.state in ("Failed", "Refunded"):
        reason = payment.rejection_reason or "the biller could not process it"
        return f"Payment failed: {reason}. Your money has been returned"
    return "Your payment is being processed"


def to_payment_out(payment: Payment) -> PaymentOut:
    return PaymentOut(
        id=payment.id,
        reference=payment.reference,
        state=payment.state,
        bill_amount=payment.bill_amount,
        fee_amount=payment.fee_amount,
        total_amount=payment.total_amount,
        channel=payment.channel,
        message=customer_message(payment),
        rejection_reason=payment.rejection_reason,
        created_at=payment.created_at,
    )


def to_payment_detail(
    payment: Payment, history: list[PaymentStateHistory]
) -> PaymentDetailOut:
    return PaymentDetailOut(
        **to_payment_out(payment).model_dump(),
        history=[HistoryItemOut.model_validate(h) for h in history],
    )