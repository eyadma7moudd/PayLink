from decimal import Decimal

from sqlalchemy.orm import Session

from src.models.top_up import TopUp
from src.models.user import User
from src.models.wallet import Wallet
from src.services.ledger_service import record_top_up


def process_card_payment(amount: Decimal) -> bool:
    """
    Simulate card payment authorization.

    Replace this with a real payment gateway integration later.
    """
    return amount > Decimal("0.00")


def process_top_up(
    db: Session,
    wallet: Wallet,
    current_user: User,
    amount: Decimal,
    method: str,
) -> TopUp:
    """Process a card or agent cash wallet top-up."""

    if amount <= Decimal("0.00"):
        raise ValueError("Top-up amount must be greater than zero.")

    if method == "CARD":
        if current_user.role != "CUSTOMER":
            raise ValueError("Only customers can use card top-ups.")

        if not process_card_payment(amount):
            raise ValueError("Card payment failed.")

        agent_id = None

    elif method == "CASH":
        if current_user.role != "AGENT":
            raise ValueError("Only agents can perform cash top-ups.")

        agent_id = current_user.id

    else:
        raise ValueError("Unsupported top-up method.")

    top_up = TopUp(
        wallet_id=wallet.id,
        agent_id=agent_id,
        method=method,
        amount=amount,
        status="COMPLETED",
    )

    db.add(top_up)
    db.flush()

    record_top_up(db, top_up)

    return top_up