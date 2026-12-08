from decimal import Decimal
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from src.services.wallet_service import (
    has_sufficient_balance,
    lock_wallet,
)


def test_lock_wallet_uses_for_update():
    wallet_id = uuid4()
    expected_wallet = Mock()

    db = Mock()
    db.execute.return_value.scalar_one_or_none.return_value = expected_wallet

    result = lock_wallet(db, wallet_id)

    statement = db.execute.call_args.args[0]

    compiled_sql = str(statement.compile(dialect=postgresql.dialect()))

    assert "FOR UPDATE" in compiled_sql
    assert result is expected_wallet
    db.execute.assert_called_once()


def test_lock_wallet_returns_none_when_wallet_does_not_exist():
    db = Mock()
    db.execute.return_value.scalar_one_or_none.return_value = None

    result = lock_wallet(db, uuid4())

    assert result is None


@patch("src.services.wallet_service.get_wallet_balance")
@patch("src.services.wallet_service.lock_wallet")
def test_has_sufficient_balance_returns_true(
    mock_lock_wallet,
    mock_get_balance,
):
    wallet_id = uuid4()
    wallet = Mock()
    wallet.id = wallet_id

    mock_lock_wallet.return_value = wallet
    mock_get_balance.return_value = {
        "available_balance": Decimal("500.00"),
        "held_balance": Decimal("100.00"),
    }

    db = Mock()

    result = has_sufficient_balance(
        db=db,
        wallet_id=wallet_id,
        amount=Decimal("400.00"),
    )

    assert result is True
    mock_lock_wallet.assert_called_once_with(db, wallet_id)
    mock_get_balance.assert_called_once_with(db, wallet_id)


@patch("src.services.wallet_service.get_wallet_balance")
@patch("src.services.wallet_service.lock_wallet")
def test_has_sufficient_balance_returns_false(
    mock_lock_wallet,
    mock_get_balance,
):
    wallet_id = uuid4()
    wallet = Mock()
    wallet.id = wallet_id

    mock_lock_wallet.return_value = wallet
    mock_get_balance.return_value = {
        "available_balance": Decimal("500.00"),
        "held_balance": Decimal("100.00"),
    }

    db = Mock()

    result = has_sufficient_balance(
        db=db,
        wallet_id=wallet_id,
        amount=Decimal("700.00"),
    )

    assert result is False


@patch("src.services.wallet_service.lock_wallet")
def test_has_sufficient_balance_raises_when_wallet_not_found(
    mock_lock_wallet,
):
    mock_lock_wallet.return_value = None

    db = Mock()

    with pytest.raises(ValueError, match="Wallet not found."):
        has_sufficient_balance(
            db=db,
            wallet_id=uuid4(),
            amount=Decimal("100.00"),
        )


@pytest.mark.parametrize(
    "amount",
    [
        Decimal("0.00"),
        Decimal("-100.00"),
    ],
)
def test_has_sufficient_balance_rejects_invalid_amount(amount):
    db = Mock()

    with pytest.raises(
        ValueError,
        match="Payment amount must be greater than zero.",
    ):
        has_sufficient_balance(
            db=db,
            wallet_id=uuid4(),
            amount=amount,
        )
