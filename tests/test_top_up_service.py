from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from src.models.top_up import TopUp
from src.services.top_up_service import process_top_up


def create_test_data(role="CUSTOMER"):
    wallet = SimpleNamespace(
        id=uuid4(),
        user_id=uuid4(),
    )

    user = SimpleNamespace(
        id=uuid4(),
        role=role,
    )

    db = MagicMock()

    return db, wallet, user


@patch("src.services.top_up_service.record_top_up")
def test_customer_card_top_up_success(mock_record_top_up):
    db, wallet, user = create_test_data("CUSTOMER")

    amount = Decimal("100.00")

    result = process_top_up(
        db=db,
        wallet=wallet,
        current_user=user,
        amount=amount,
        method="CARD",
    )

    assert isinstance(result, TopUp)
    assert result.wallet_id == wallet.id
    assert result.agent_id is None
    assert result.method == "CARD"
    assert result.amount == amount
    assert result.status == "COMPLETED"

    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()
    mock_record_top_up.assert_called_once_with(db, result)
    db.commit.assert_not_called()


@patch("src.services.top_up_service.record_top_up")
def test_agent_cash_top_up_success(mock_record_top_up):
    db, wallet, user = create_test_data("AGENT")

    amount = Decimal("200.00")

    result = process_top_up(
        db=db,
        wallet=wallet,
        current_user=user,
        amount=amount,
        method="CASH",
    )

    assert isinstance(result, TopUp)
    assert result.wallet_id == wallet.id
    assert result.agent_id == user.id
    assert result.method == "CASH"
    assert result.amount == amount
    assert result.status == "COMPLETED"

    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()
    mock_record_top_up.assert_called_once_with(db, result)
    db.commit.assert_not_called()


def test_customer_cannot_use_cash_top_up():
    db, wallet, user = create_test_data("CUSTOMER")

    with pytest.raises(ValueError, match="Only agents"):
        process_top_up(
            db=db,
            wallet=wallet,
            current_user=user,
            amount=Decimal("100.00"),
            method="CASH",
        )

    db.add.assert_not_called()
    db.flush.assert_not_called()


def test_agent_cannot_use_card_top_up():
    db, wallet, user = create_test_data("AGENT")

    with pytest.raises(ValueError, match="Only customers"):
        process_top_up(
            db=db,
            wallet=wallet,
            current_user=user,
            amount=Decimal("100.00"),
            method="CARD",
        )

    db.add.assert_not_called()
    db.flush.assert_not_called()


@pytest.mark.parametrize(
    "amount",
    [
        Decimal("0.00"),
        Decimal("-100.00"),
    ],
)
def test_top_up_rejects_invalid_amount(amount):
    db, wallet, user = create_test_data()

    with pytest.raises(
        ValueError,
        match="Top-up amount must be greater than zero.",
    ):
        process_top_up(
            db=db,
            wallet=wallet,
            current_user=user,
            amount=amount,
            method="CARD",
        )

    db.add.assert_not_called()
    db.flush.assert_not_called()


@patch(
    "src.services.top_up_service.process_card_payment",
    return_value=False,
)
def test_failed_card_payment_does_not_create_top_up(mock_card_payment):
    db, wallet, user = create_test_data("CUSTOMER")

    with (
        patch("src.services.top_up_service.record_top_up") as mock_record,
        pytest.raises(ValueError, match="Card payment failed."),
    ):
        process_top_up(
            db=db,
            wallet=wallet,
            current_user=user,
            amount=Decimal("100.00"),
            method="CARD",
        )

    mock_card_payment.assert_called_once_with(Decimal("100.00"))
    mock_record.assert_not_called()
    db.add.assert_not_called()
    db.flush.assert_not_called()

@patch("src.services.ledger_service.queue_event")
def test_successful_top_up_creates_ledger_entry_and_event(mock_queue_event):
    db, wallet, user = create_test_data("CUSTOMER")

    result = process_top_up(
        db=db,
        wallet=wallet,
        current_user=user,
        amount=Decimal("100.00"),
        method="CARD",
    )

    assert isinstance(result, TopUp)

    # TopUp and LedgerEntry must both be added.
    assert db.add.call_count == 2

    added_objects = [call.args[0] for call in db.add.call_args_list]

    top_up_records = [
        obj for obj in added_objects if isinstance(obj, TopUp)
    ]
    ledger_entries = [
        obj for obj in added_objects
        if obj.__class__.__name__ == "LedgerEntry"
    ]

    assert len(top_up_records) == 1
    assert len(ledger_entries) == 1

    ledger_entry = ledger_entries[0]

    assert ledger_entry.wallet_id == wallet.id
    assert ledger_entry.top_up_id == result.id
    assert ledger_entry.entry_type == "TOP_UP"
    assert ledger_entry.bucket == "AVAILABLE"
    assert ledger_entry.amount == Decimal("100.00")

    # WalletCredited event must be queued.
    mock_queue_event.assert_called_once()

    db.commit.assert_not_called()