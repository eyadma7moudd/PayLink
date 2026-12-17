from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user
from src.db.session import get_db
from src.models.user import User
from src.models.wallet import Wallet
from src.schemas.wallet import (
    TopUpCreateRequest,
    TopUpResponse,
    WalletBalanceResponse,
    WalletHistoryItem,
    WalletHistoryResponse,
)
from src.services.ledger_service import (
    get_wallet_balance,
    get_wallet_history,
)
from src.services.top_up_service import process_top_up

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

@router.post(
    "/top-ups",
    response_model=TopUpResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_wallet_top_up(
    request: TopUpCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Determine which wallet the user can top up.
    if current_user.role == "CUSTOMER":
        if (
            request.method != "CARD"
            or (
                request.target_user_id is not None
                and request.target_user_id != current_user.id
            )
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Customers can only top up their own wallet using a card.",
                        )

        target_user_id = current_user.id

    elif current_user.role == "AGENT":
        if request.method != "CASH" or request.target_user_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agents can only perform cash top-ups for customers.",
            )

        target_user = db.get(User, request.target_user_id)

        if target_user is None or target_user.role != "CUSTOMER":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Agents can only top up customer wallets.",
            )

        target_user_id = target_user.id

    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to perform wallet top-ups.",
        )

    # Find the target wallet.
    wallet = db.scalar(
        select(Wallet).where(Wallet.user_id == target_user_id)
    )

    if wallet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found.",
        )

    # Process the top-up.
    try:
        top_up = process_top_up(
            db=db,
            wallet=wallet,
            current_user=current_user,
            amount=request.amount,
            method=request.method,
        )

    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    # Commit the top-up and ledger entry together.
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    return top_up