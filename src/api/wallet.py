from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user
from src.db.session import get_db
from src.models.user import User
from src.models.wallet import Wallet
from src.schemas.wallet import (
    WalletBalanceResponse,
    WalletHistoryItem,
    WalletHistoryResponse,
)
from src.services.ledger_service import (
    get_wallet_balance,
    get_wallet_history,
)

router = APIRouter(prefix="/wallet", tags=["Wallet"])


@router.get(
    "/balance",
    response_model=WalletBalanceResponse,
)
def wallet_balance(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wallet = db.scalar(
        select(Wallet).where(Wallet.user_id == current_user.id)
    )

    if wallet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found.",
        )

    balances = get_wallet_balance(db, wallet.id)

    return WalletBalanceResponse(
        wallet_id=wallet.id,
        currency=wallet.currency,
        available_balance=balances["available_balance"],
        held_balance=balances["held_balance"],
    )

@router.get(
    "/history",
    response_model=WalletHistoryResponse,
)
def wallet_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    wallet = db.scalar(
        select(Wallet).where(Wallet.user_id == current_user.id)
    )

    if wallet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found.",
        )

    entries = get_wallet_history(
        db=db,
        wallet_id=wallet.id,
        limit=limit,
        offset=offset,
    )

    return WalletHistoryResponse(
        wallet_id=wallet.id,
        transactions=[
            WalletHistoryItem.model_validate(entry)
            for entry in entries
        ],
    )