from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.wallet import Wallet
from src.services.ledger_service import get_wallet_balance


def lock_wallet(db: Session, wallet_id: UUID) -> Wallet | None:
    statement = select(Wallet).where(Wallet.id == wallet_id).with_for_update()

    result = db.execute(statement)

    return result.scalar_one_or_none()


def has_sufficient_balance(
    db: Session,
    wallet_id: UUID,
    amount: Decimal,
) -> bool:

    if amount <= Decimal("0.00"):
        raise ValueError("Payment amount must be greater than zero.")

    wallet = lock_wallet(db, wallet_id)

    if wallet is None:
        raise ValueError("Wallet not found.")

    balances = get_wallet_balance(db, wallet.id)

    return balances["available_balance"] >= amount

def create_wallet(db: Session, user_id: UUID) -> Wallet:
    wallet = Wallet(
        user_id=user_id,
        currency="EGP",
    )
    db.add(wallet)
    return wallet