from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from src.models.payment import Payment
from src.models.payment_state_history import PaymentStateHistory
from src.payments.states.base import PaymentStateName
from src.payments.states.events import EVENT_TARGETS, PaymentEvent
from src.payments.states.manager import PaymentStateManager


class InvalidTransitionError(ValueError):
    pass


def new_payment(
    *,
    reference: str,
    customer_id: UUID,
    biller_service_id: UUID,
    bill_amount: Decimal,
    fee_amount: Decimal,
    agent_id: UUID | None = None,
    inquiry_id: UUID | None = None,
) -> tuple[Payment, PaymentStateHistory]:
    payment = Payment(
        id=uuid4(),
        reference=reference,
        customer_id=customer_id,
        agent_id=agent_id,
        biller_service_id=biller_service_id,
        inquiry_id=inquiry_id,
        bill_amount=bill_amount,
        fee_amount=fee_amount,
        total_amount=bill_amount + fee_amount,
        channel="AGENT" if agent_id else "DIRECT",
        state=PaymentStateName.INITIATED.value,
        retry_count=0,
    )

    history = PaymentStateHistory(
        id=uuid4(),
        payment_id=payment.id,
        from_state=None,
        to_state=PaymentStateName.INITIATED.value,
        event="CREATED",
        changed_at=datetime.now(UTC),
    )

    return payment, history


def apply_event(payment: Payment, event: PaymentEvent) -> PaymentStateHistory:
    current = PaymentStateName(payment.state)
    target = EVENT_TARGETS[event]

    if not PaymentStateManager.can_transition(current, target):
        raise InvalidTransitionError(
            f"Event {event.value} is not allowed in state {current.value}"
        )

    payment.state = PaymentStateManager.transition(current, target).value

    return PaymentStateHistory(
        id=uuid4(),
        payment_id=payment.id,
        from_state=current.value,
        to_state=target.value,
        event=event.value,
        changed_at=datetime.now(UTC),
    )