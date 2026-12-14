from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from sqlalchemy import (
    Column,
    DateTime,
    MetaData,
    Numeric,
    String,
    Table,
    Uuid,
    create_engine,
)
from sqlalchemy.orm import Session

from src.models.ledger_entry import LedgerEntry
from src.models.top_up import TopUp
from src.services.ledger_service import (
    capture_funds,
    get_wallet_balance,
    get_wallet_history,
    hold_funds,
    record_entry,
    record_top_up,
    release_funds,
)


def create_test_db():
    engine = create_engine("sqlite:///:memory:")

    metadata = MetaData()

    ledger_entries = Table(
        "ledger_entries",
        metadata,
        Column("id", Uuid(as_uuid=True), primary_key=True),
        Column("wallet_id", Uuid(as_uuid=True), nullable=False),
        Column("payment_id", Uuid(as_uuid=True), nullable=True),
        Column("hold_id", Uuid(as_uuid=True), nullable=True),
        Column("top_up_id", Uuid(as_uuid=True), nullable=True),
        Column("reference", String(50), nullable=False, default="TEST-REF"),
        Column("entry_type", String(20), nullable=False, default="TEST"),
        Column("bucket", String(10), nullable=False),
        Column("amount", Numeric(12, 2), nullable=False),
        Column(
            "created_at",
            DateTime(timezone=True),
            nullable=False,
            default=lambda: datetime.now(UTC),
        ),
    )

    metadata.create_all(engine)

    return engine, ledger_entries

def test_empty_wallet_returns_zero_balances():
    engine, _ = create_test_db()

    try:
        wallet_id = uuid4()

        with Session(engine) as db:
            result = get_wallet_balance(db, wallet_id)

        assert result["available_balance"] == Decimal("0.00")
        assert result["held_balance"] == Decimal("0.00")

    finally:
        engine.dispose()


def test_wallet_balance_after_deposit():
    engine, ledger_entries = create_test_db()

    try:
        wallet_id = uuid4()

        with engine.begin() as connection:
            connection.execute(
                ledger_entries.insert().values(
                    id=uuid4(),
                    wallet_id=wallet_id,
                    bucket="AVAILABLE",
                    amount=Decimal("1000.00"),
                )
            )

        with Session(engine) as db:
            result = get_wallet_balance(db, wallet_id)

        assert result["available_balance"] == Decimal("1000.00")
        assert result["held_balance"] == Decimal("0.00")

    finally:
        engine.dispose()


def test_wallet_balance_after_hold():
    engine, ledger_entries = create_test_db()

    try:
        wallet_id = uuid4()

        entries = [
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("1000.00"),
            },
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("-400.00"),
            },
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "HELD",
                "amount": Decimal("400.00"),
            },
        ]

        with engine.begin() as connection:
            connection.execute(ledger_entries.insert(), entries)

        with Session(engine) as db:
            result = get_wallet_balance(db, wallet_id)

        assert result["available_balance"] == Decimal("600.00")
        assert result["held_balance"] == Decimal("400.00")

    finally:
        engine.dispose()


def test_wallet_balance_after_capture():
    engine, ledger_entries = create_test_db()

    try:
        wallet_id = uuid4()

        entries = [
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("1000.00"),
            },
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("-400.00"),
            },
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "HELD",
                "amount": Decimal("400.00"),
            },
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "HELD",
                "amount": Decimal("-400.00"),
            },
        ]

        with engine.begin() as connection:
            connection.execute(ledger_entries.insert(), entries)

        with Session(engine) as db:
            result = get_wallet_balance(db, wallet_id)

        assert result["available_balance"] == Decimal("600.00")
        assert result["held_balance"] == Decimal("0.00")

    finally:
        engine.dispose()


def test_wallet_balance_after_release():
    engine, ledger_entries = create_test_db()

    try:
        wallet_id = uuid4()

        entries = [
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("1000.00"),
            },
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("-400.00"),
            },
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "HELD",
                "amount": Decimal("400.00"),
            },
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("400.00"),
            },
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "HELD",
                "amount": Decimal("-400.00"),
            },
        ]

        with engine.begin() as connection:
            connection.execute(ledger_entries.insert(), entries)

        with Session(engine) as db:
            result = get_wallet_balance(db, wallet_id)

        assert result["available_balance"] == Decimal("1000.00")
        assert result["held_balance"] == Decimal("0.00")

    finally:
        engine.dispose()

def test_get_wallet_history_returns_only_wallet_entries():
    engine, ledger_entries = create_test_db()

    try:
        wallet_id = uuid4()
        another_wallet_id = uuid4()

        entries = [
            {
                "id": uuid4(),
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("100.00"),
                "created_at": datetime(2026, 1, 1, tzinfo=UTC),
            },
            {
                "id": uuid4(),
                "wallet_id": another_wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("200.00"),
                "created_at": datetime(2026, 1, 2, tzinfo=UTC),
            },
        ]

        with engine.begin() as connection:
            connection.execute(ledger_entries.insert(), entries)

        with Session(engine) as db:
            result = get_wallet_history(db, wallet_id)

        assert len(result) == 1
        assert result[0].wallet_id == wallet_id

    finally:
        engine.dispose()


def test_get_wallet_history_returns_newest_first():
    engine, ledger_entries = create_test_db()

    try:
        wallet_id = uuid4()

        oldest_id = uuid4()
        middle_id = uuid4()
        newest_id = uuid4()

        entries = [
            {
                "id": oldest_id,
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("100.00"),
                "created_at": datetime(2026, 1, 1, tzinfo=UTC),
            },
            {
                "id": middle_id,
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("200.00"),
                "created_at": datetime(2026, 1, 2, tzinfo=UTC),
            },
            {
                "id": newest_id,
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("300.00"),
                "created_at": datetime(2026, 1, 3, tzinfo=UTC),
            },
        ]

        with engine.begin() as connection:
            connection.execute(ledger_entries.insert(), entries)

        with Session(engine) as db:
            result = get_wallet_history(db, wallet_id)

        assert [entry.id for entry in result] == [
            newest_id,
            middle_id,
            oldest_id,
        ]

    finally:
        engine.dispose()


def test_get_wallet_history_applies_limit_and_offset():
    engine, ledger_entries = create_test_db()

    try:
        wallet_id = uuid4()

        entry_ids = [uuid4() for _ in range(5)]

        entries = [
            {
                "id": entry_ids[index],
                "wallet_id": wallet_id,
                "bucket": "AVAILABLE",
                "amount": Decimal("100.00"),
                "created_at": datetime(
                    2026, 1, index + 1, tzinfo=UTC
                ),
            }
            for index in range(5)
        ]

        with engine.begin() as connection:
            connection.execute(ledger_entries.insert(), entries)

        with Session(engine) as db:
            result = get_wallet_history(
                db,
                wallet_id,
                limit=2,
                offset=1,
            )

        assert len(result) == 2
        assert [entry.id for entry in result] == [
            entry_ids[3],
            entry_ids[2],
        ]

    finally:
        engine.dispose()


def test_get_wallet_history_returns_empty_list():
    engine, _ = create_test_db()

    try:
        wallet_id = uuid4()

        with Session(engine) as db:
            result = get_wallet_history(db, wallet_id)

        assert result == []

    finally:
        engine.dispose()

def test_record_entry_adds_ledger_entry_to_session():
    db = MagicMock()
    wallet_id = uuid4()

    result = record_entry(
        db=db,
        wallet_id=wallet_id,
        reference="TOPUP-001",
        entry_type="TOP_UP",
        bucket="AVAILABLE",
        amount=Decimal("500.00"),
    )

    assert isinstance(result, LedgerEntry)
    assert result.wallet_id == wallet_id
    assert result.reference == "TOPUP-001"
    assert result.entry_type == "TOP_UP"
    assert result.bucket == "AVAILABLE"
    assert result.amount == Decimal("500.00")

    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()
    db.commit.assert_not_called()


def test_record_completed_top_up():
    db = MagicMock()

    wallet_id = uuid4()
    top_up_id = uuid4()

    top_up = TopUp(
        id=top_up_id,
        wallet_id=wallet_id,
        amount=Decimal("500.00"),
        status="COMPLETED",
        method="CARD",
    )

    result = record_top_up(db, top_up)

    assert isinstance(result, LedgerEntry)
    assert result.wallet_id == wallet_id
    assert result.top_up_id == top_up_id
    assert result.reference == f"TOPUP-{top_up_id}"
    assert result.entry_type == "TOP_UP"
    assert result.bucket == "AVAILABLE"
    assert result.amount == Decimal("500.00")

    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()
    db.commit.assert_not_called()


def test_record_pending_top_up_raises_error():
    db = MagicMock()

    top_up = TopUp(
        id=uuid4(),
        wallet_id=uuid4(),
        amount=Decimal("500.00"),
        status="PENDING",
        method="CARD",
    )

    with pytest.raises(ValueError):
        record_top_up(db, top_up)

    db.add.assert_not_called()
    db.flush.assert_not_called()


def test_record_failed_top_up_raises_error():
    db = MagicMock()

    top_up = TopUp(
        id=uuid4(),
        wallet_id=uuid4(),
        amount=Decimal("500.00"),
        status="FAILED",
        method="CARD",
    )

    with pytest.raises(ValueError):
        record_top_up(db, top_up)

    db.add.assert_not_called()
    db.flush.assert_not_called()


@pytest.mark.parametrize(
    "amount",
    [
        Decimal("0.00"),
        Decimal("-100.00"),
    ],
)
def test_record_top_up_rejects_invalid_amount(amount):
    db = MagicMock()

    top_up = TopUp(
        id=uuid4(),
        wallet_id=uuid4(),
        amount=amount,
        status="COMPLETED",
        method="CARD",
    )

    with pytest.raises(ValueError):
        record_top_up(db, top_up)

    db.add.assert_not_called()
    db.flush.assert_not_called()


def test_hold_funds_successfully():
    wallet_id = uuid4()
    payment_id = uuid4()

    wallet = MagicMock()
    wallet.id = wallet_id

    db = MagicMock()
    db.scalar.side_effect = [
        wallet,  # Wallet exists
        None,  # No existing hold for this payment
    ]

    with (
        patch(
            "src.services.ledger_service.get_wallet_balance",
            return_value={
                "available_balance": Decimal("1000.00"),
                "held_balance": Decimal("0.00"),
            },
        ),
        patch("src.services.ledger_service.record_entry") as mock_record_entry,
    ):
        result = hold_funds(
            db=db,
            wallet_id=wallet_id,
            payment_id=payment_id,
            amount=Decimal("300.00"),
        )

    # Check the Hold record
    assert result.wallet_id == wallet_id
    assert result.payment_id == payment_id
    assert result.amount == Decimal("300.00")
    assert result.status == "ACTIVE"

    # Check that the Hold was added and flushed
    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()

    # Check that exactly two ledger entries were requested
    assert mock_record_entry.call_count == 2

    first_entry = mock_record_entry.call_args_list[0].kwargs
    second_entry = mock_record_entry.call_args_list[1].kwargs

    assert first_entry["entry_type"] == "HOLD"
    assert first_entry["bucket"] == "AVAILABLE"
    assert first_entry["amount"] == Decimal("-300.00")

    assert second_entry["entry_type"] == "HOLD"
    assert second_entry["bucket"] == "HELD"
    assert second_entry["amount"] == Decimal("300.00")

    # The service must not commit the transaction
    db.commit.assert_not_called()


def test_hold_funds_insufficient_balance():
    wallet_id = uuid4()
    payment_id = uuid4()

    wallet = MagicMock()
    wallet.id = wallet_id

    db = MagicMock()
    db.scalar.side_effect = [
        wallet,
        None,
    ]

    with (
        patch(
            "src.services.ledger_service.get_wallet_balance",
            return_value={
                "available_balance": Decimal("200.00"),
                "held_balance": Decimal("0.00"),
            },
        ),
        patch("src.services.ledger_service.record_entry") as mock_record_entry,
        pytest.raises(ValueError, match="Insufficient available balance"),
    ):
        hold_funds(
            db=db,
            wallet_id=wallet_id,
            payment_id=payment_id,
            amount=Decimal("300.00"),
        )

    db.add.assert_not_called()
    mock_record_entry.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.parametrize(
    "amount",
    [
        Decimal("0.00"),
        Decimal("-100.00"),
    ],
)
def test_hold_funds_invalid_amount(amount):
    db = MagicMock()

    with pytest.raises(
        ValueError,
        match="Hold amount must be greater than zero",
    ):
        hold_funds(
            db=db,
            wallet_id=uuid4(),
            payment_id=uuid4(),
            amount=amount,
        )

    db.scalar.assert_not_called()
    db.add.assert_not_called()
    db.flush.assert_not_called()


def test_release_funds_successfully():
    db = MagicMock()

    hold = MagicMock()
    hold.id = uuid4()
    hold.wallet_id = uuid4()
    hold.payment_id = uuid4()
    hold.amount = Decimal("400.00")
    hold.status = "ACTIVE"

    wallet = MagicMock()

    db.scalar.side_effect = [
        hold,  # First query: find hold
        wallet,  # Second query: find and lock wallet
        hold,  # Third query: lock and retrieve hold again
    ]

    with patch("src.services.ledger_service.record_entry") as mock_record_entry:
        result = release_funds(
            db=db,
            payment_id=hold.payment_id,
        )

    assert result == hold
    assert hold.status == "RELEASED"
    assert hold.closed_at is not None

    assert mock_record_entry.call_count == 2

    calls = mock_record_entry.call_args_list

    assert calls[0].kwargs["bucket"] == "AVAILABLE"
    assert calls[0].kwargs["amount"] == Decimal("400.00")

    assert calls[1].kwargs["bucket"] == "HELD"
    assert calls[1].kwargs["amount"] == Decimal("-400.00")

    db.flush.assert_called_once()


def test_release_funds_already_released():
    db = MagicMock()

    hold = MagicMock()
    hold.id = uuid4()
    hold.wallet_id = uuid4()
    hold.payment_id = uuid4()
    hold.amount = Decimal("400.00")
    hold.status = "RELEASED"

    wallet = MagicMock()

    db.scalar.side_effect = [
        hold,
        wallet,
        hold,
    ]

    with (
        patch("src.services.ledger_service.record_entry") as mock_record_entry,
        pytest.raises(
            ValueError,
            match="Only active holds can be released",
        ),
    ):
        release_funds(
            db=db,
            payment_id=hold.payment_id,
        )

    mock_record_entry.assert_not_called()


def test_capture_funds_successfully():
    hold = MagicMock()
    hold.id = uuid4()
    hold.wallet_id = uuid4()
    hold.payment_id = uuid4()
    hold.amount = Decimal("400.00")
    hold.status = "ACTIVE"

    wallet = MagicMock()

    db = MagicMock()
    db.scalar.side_effect = [
        hold,
        wallet,
        hold,
    ]

    with patch("src.services.ledger_service.record_entry") as mock_record_entry:
        result = capture_funds(
            db=db,
            payment_id=hold.payment_id,
        )

    assert result == hold
    assert hold.status == "CAPTURED"
    assert hold.closed_at is not None

    mock_record_entry.assert_called_once_with(
        db=db,
        wallet_id=hold.wallet_id,
        reference=f"CAPTURE-{hold.id}",
        entry_type="CAPTURE",
        bucket="HELD",
        amount=Decimal("-400.00"),
        payment_id=hold.payment_id,
        hold_id=hold.id,
    )

    db.flush.assert_called_once()


def test_capture_funds_no_hold_found():
    db = MagicMock()
    db.scalar.return_value = None

    with pytest.raises(
        ValueError,
        match="No hold found for this payment",
    ):
        capture_funds(
            db=db,
            payment_id=uuid4(),
        )

    db.scalar.assert_called_once()
    db.add.assert_not_called()
    db.flush.assert_not_called()


def test_capture_funds_already_captured():
    hold = MagicMock()
    hold.id = uuid4()
    hold.wallet_id = uuid4()
    hold.payment_id = uuid4()
    hold.amount = Decimal("400.00")
    hold.status = "CAPTURED"

    wallet = MagicMock()

    db = MagicMock()
    db.scalar.side_effect = [
        hold,  # First query: find hold
        wallet,  # Second query: find and lock wallet
        hold,  # Third query: retrieve hold again
    ]

    with (
        patch("src.services.ledger_service.record_entry") as mock_record_entry,
        pytest.raises(
            ValueError,
            match="Only active holds can be captured",
        ),
    ):
        capture_funds(
            db=db,
            payment_id=hold.payment_id,
        )

    mock_record_entry.assert_not_called()
    db.flush.assert_not_called()
