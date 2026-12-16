from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.models.hold import Hold
from src.models.ledger_entry import LedgerEntry
from src.models.top_up import TopUp
from src.models.wallet import Wallet
from src.payments.event_dispatch import queue_event
from src.payments.wallet_events import (
    FundsCaptured,
    FundsHeld,
    FundsReleased,
    WalletCredited,
)


def get_wallet_balance(db: Session, wallet_id: UUID) -> dict:
    statement = (
        select(
            LedgerEntry.bucket,
            func.sum(LedgerEntry.amount).label("balance"),
        )
        .where(LedgerEntry.wallet_id == wallet_id)
        .group_by(LedgerEntry.bucket)
    )

    results = db.execute(statement).all()

    balances = {
        "AVAILABLE": Decimal("0.00"),
        "HELD": Decimal("0.00"),
    }

    for bucket, balance in results:
        if bucket in balances:
            balances[bucket] = balance or Decimal("0.00")

    return {
        "available_balance": balances["AVAILABLE"],
        "held_balance": balances["HELD"],
    }


def record_entry(
    db: Session,
    wallet_id: UUID,
    reference: str,
    entry_type: str,
    bucket: str,
    amount: Decimal,
    top_up_id: UUID | None = None,
    payment_id: UUID | None = None,
    hold_id: UUID | None = None,
) -> LedgerEntry:

    entry = LedgerEntry(
        wallet_id=wallet_id,
        payment_id=payment_id,
        hold_id=hold_id,
        top_up_id=top_up_id,
        reference=reference,
        entry_type=entry_type,
        bucket=bucket,
        amount=amount,
    )

    db.add(entry)
    db.flush()

    return entry


def record_top_up(
    db: Session,
    top_up: TopUp,
) -> LedgerEntry:

    if top_up.status != "COMPLETED":
        raise ValueError("Only completed top-ups can credit a wallet.")

    if top_up.amount <= Decimal("0.00"):
        raise ValueError("Top-up amount must be greater than zero.")

    entry = record_entry(
        db=db,
        wallet_id=top_up.wallet_id,
        reference=f"TOPUP-{top_up.id}",
        entry_type="TOP_UP",
        bucket="AVAILABLE",
        amount=top_up.amount,
        top_up_id=top_up.id,
    )

    queue_event(
        db,
        WalletCredited(
            wallet_id=top_up.wallet_id,
            amount=top_up.amount,
            occurred_at=datetime.now(UTC),
            reference=f"TOPUP-{top_up.id}",
        ),
    )

    return entry


def hold_funds(
    db: Session,
    wallet_id: UUID,
    payment_id: UUID,
    amount: Decimal,
) -> Hold:

    # 1. Validate the amount
    if amount <= Decimal("0.00"):
        raise ValueError("Hold amount must be greater than zero.")

    # 2. Lock the wallet row to prevent concurrent holds
    wallet = db.scalar(select(Wallet).where(Wallet.id == wallet_id).with_for_update())

    if wallet is None:
        raise ValueError("Wallet not found.")

    # 3. Prevent creating another hold for the same payment
    existing_hold = db.scalar(select(Hold).where(Hold.payment_id == payment_id))

    if existing_hold is not None:
        raise ValueError("A hold already exists for this payment.")

    # 4. Calculate the current wallet balance
    balances = get_wallet_balance(db, wallet_id)

    available_balance = balances["available_balance"]

    # 5. Check sufficient funds
    if available_balance < amount:
        raise ValueError("Insufficient available balance.")

    # 6. Create the Hold record
    hold = Hold(
        wallet_id=wallet_id,
        payment_id=payment_id,
        amount=amount,
        status="ACTIVE",
    )

    db.add(hold)
    db.flush()

    # 7. Create the AVAILABLE ledger entry
    record_entry(
        db=db,
        wallet_id=wallet_id,
        reference=f"HOLD-{hold.id}",
        entry_type="HOLD",
        bucket="AVAILABLE",
        amount=-amount,
        payment_id=payment_id,
        hold_id=hold.id,
    )

    # 8. Create the HELD ledger entry
    record_entry(
        db=db,
        wallet_id=wallet_id,
        reference=f"HOLD-{hold.id}",
        entry_type="HOLD",
        bucket="HELD",
        amount=amount,
        payment_id=payment_id,
        hold_id=hold.id,
    )

    queue_event(
        db,
        FundsHeld(
            wallet_id=wallet_id,
            amount=amount,
            occurred_at=datetime.now(UTC),
            payment_id=payment_id,
        ),
    )

    return hold


def release_funds(
    db: Session,
    payment_id: UUID,
) -> Hold:
    # Find the hold associated with this payment.
    hold = db.scalar(select(Hold).where(Hold.payment_id == payment_id))

    if hold is None:
        raise ValueError("No hold found for this payment.")

    # Lock the wallet to prevent concurrent balance modifications.
    wallet = db.scalar(
        select(Wallet).where(Wallet.id == hold.wallet_id).with_for_update()
    )

    if wallet is None:
        raise ValueError("Wallet not found.")

    # Lock and retrieve the hold again after acquiring the wallet lock.
    hold = db.scalar(
        select(Hold).where(Hold.payment_id == payment_id).with_for_update()
    )

    if hold is None:
        raise ValueError("No hold found for this payment.")

    if hold.status != "ACTIVE":
        raise ValueError("Only active holds can be released.")

    # Return the money to the available balance.
    record_entry(
        db=db,
        wallet_id=hold.wallet_id,
        reference=f"RELEASE-{hold.id}",
        entry_type="RELEASE",
        bucket="AVAILABLE",
        amount=hold.amount,
        payment_id=payment_id,
        hold_id=hold.id,
    )

    # Remove the money from the held balance.
    record_entry(
        db=db,
        wallet_id=hold.wallet_id,
        reference=f"RELEASE-{hold.id}",
        entry_type="RELEASE",
        bucket="HELD",
        amount=-hold.amount,
        payment_id=payment_id,
        hold_id=hold.id,
    )

    # Update the hold.
    hold.status = "RELEASED"
    hold.closed_at = func.now()

    db.flush()

    queue_event(
        db,
        FundsReleased(
            wallet_id=hold.wallet_id,
            amount=hold.amount,
            occurred_at=datetime.now(UTC),
            payment_id=payment_id,
        ),
    )

    return hold


def capture_funds(
    db: Session,
    payment_id: UUID,
) -> Hold:
    # 1. Find the hold associated with this payment.
    hold = db.scalar(select(Hold).where(Hold.payment_id == payment_id))

    if hold is None:
        raise ValueError("No hold found for this payment.")

    # 2. Lock the wallet to prevent concurrent balance modifications.
    wallet = db.scalar(
        select(Wallet).where(Wallet.id == hold.wallet_id).with_for_update()
    )

    if wallet is None:
        raise ValueError("Wallet not found.")

    # 3. Lock and retrieve the hold again.
    hold = db.scalar(
        select(Hold).where(Hold.payment_id == payment_id).with_for_update()
    )

    if hold is None:
        raise ValueError("No hold found for this payment.")

    # 4. Only active holds can be captured.
    if hold.status != "ACTIVE":
        raise ValueError("Only active holds can be captured.")

    # 5. Remove the captured amount from the HELD bucket.
    record_entry(
        db=db,
        wallet_id=hold.wallet_id,
        reference=f"CAPTURE-{hold.id}",
        entry_type="CAPTURE",
        bucket="HELD",
        amount=-hold.amount,
        payment_id=payment_id,
        hold_id=hold.id,
    )

    # 6. Update the hold status.
    hold.status = "CAPTURED"
    hold.closed_at = func.now()

    db.flush()

    queue_event(
        db,
        FundsCaptured(
            wallet_id=hold.wallet_id,
            amount=hold.amount,
            occurred_at=datetime.now(UTC),
            payment_id=payment_id,
        ),
    )

    return hold


def get_wallet_history(
    db: Session,
    wallet_id: UUID,
    limit: int = 20,
    offset: int = 0,
) -> list[LedgerEntry]:
    statement = (
        select(LedgerEntry)
        .where(LedgerEntry.wallet_id == wallet_id)
        .order_by(LedgerEntry.created_at.desc())
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())