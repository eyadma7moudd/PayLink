from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.commission import Commission
from src.models.payment import Payment
from src.models.wallet import Wallet
from src.payments.event_dispatch import queue_event
from src.payments.states.base import PaymentStateName
from src.payments.wallet_events import CommissionCredited
from src.services.ledger_service import record_entry

COMMISSION_RATE = Decimal("0.40")


def create_agent_commission(
    db: Session,
    payment_id: UUID,
) -> Commission | None:

    # 1. Retrieve and lock the payment.
    payment = db.scalar(
        select(Payment)
        .where(Payment.id == payment_id)
        .with_for_update()
    )

    if payment is None:
        raise ValueError("Payment not found.")

    # 2. Only completed payments qualify.
    if payment.state != PaymentStateName.COMPLETED.value:
        return None

    # 3. Direct payments do not generate agent commissions.
    if payment.channel != "AGENT" or payment.agent_id is None:
        return None

    # 4. Check whether this payment already has a commission.
    existing_commission = db.scalar(
        select(Commission).where(
            Commission.payment_id == payment.id
        )
    )

    if existing_commission is not None:
        return existing_commission

    # 5. Calculate the agent's commission.
    commission_amount = (
        payment.fee_amount * COMMISSION_RATE
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

    if commission_amount <= Decimal("0.00"):
        return None

    # 6. Find and lock the agent's wallet.
    wallet = db.scalar(
        select(Wallet)
        .where(Wallet.user_id == payment.agent_id)
        .with_for_update()
    )

    if wallet is None:
        raise ValueError("Agent wallet not found.")

    # 7. Create the commission record.
    commission = Commission(
        payment_id=payment.id,
        agent_id=payment.agent_id,
        amount=commission_amount,
        credited_at=datetime.now(UTC),
    )

    db.add(commission)
    db.flush()

    # 8. Credit the agent's AVAILABLE wallet balance.
    record_entry(
        db=db,
        wallet_id=wallet.id,
        reference=f"COMMISSION-{payment.id}",
        entry_type="COMMISSION",
        bucket="AVAILABLE",
        amount=commission_amount,
        payment_id=payment.id,
    )

    queue_event(
        db,
        CommissionCredited(
            wallet_id=wallet.id,
            amount=commission_amount,
            occurred_at=datetime.now(UTC),
            payment_id=payment.id,
            agent_id=payment.agent_id,
        ),
    )

    return commission