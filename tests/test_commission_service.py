from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from src.models.payment import Payment
from src.models.wallet import Wallet
from src.payments.states.base import PaymentStateName
from src.services.commission_service import create_agent_commission


def test_create_agent_commission_raises_error_when_payment_not_found():
    db = MagicMock()
    payment_id = uuid4()

    db.scalar.return_value = None

    with pytest.raises(ValueError, match="Payment not found."):
        create_agent_commission(db, payment_id)

    db.add.assert_not_called()
    db.commit.assert_not_called()

def test_create_agent_commission_returns_none_when_payment_is_not_completed():
    db = MagicMock()

    payment = MagicMock(spec=Payment)
    payment.id = uuid4()
    payment.state = PaymentStateName.FAILED.value

    db.scalar.return_value = payment

    result = create_agent_commission(db, payment.id)

    assert result is None
    db.add.assert_not_called()
    db.commit.assert_not_called()

def test_create_agent_commission_returns_none_for_direct_payment():
    db = MagicMock()

    payment = MagicMock(spec=Payment)
    payment.id = uuid4()
    payment.state = PaymentStateName.COMPLETED.value
    payment.channel = "DIRECT"
    payment.agent_id = None

    db.scalar.return_value = payment

    result = create_agent_commission(db, payment.id)

    assert result is None
    db.add.assert_not_called()
    db.commit.assert_not_called()

def test_create_agent_commission_credits_40_percent_of_service_fee():
    db = MagicMock()

    payment = MagicMock(spec=Payment)
    payment.id = uuid4()
    payment.state = PaymentStateName.COMPLETED.value
    payment.channel = "AGENT"
    payment.agent_id = uuid4()
    payment.fee_amount = Decimal("10.00")

    wallet = MagicMock(spec=Wallet)
    wallet.id = uuid4()

    # First query: payment
    # Second query: existing commission
    # Third query: agent wallet
    db.scalar.side_effect = [payment, None, wallet]

    with patch(
        "src.services.commission_service.record_entry"
    ) as mock_record_entry:

        result = create_agent_commission(db, payment.id)

    assert result is not None
    assert result.payment_id == payment.id
    assert result.agent_id == payment.agent_id
    assert result.amount == Decimal("4.00")

    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()

    mock_record_entry.assert_called_once_with(
        db=db,
        wallet_id=wallet.id,
        reference=f"COMMISSION-{payment.id}",
        entry_type="COMMISSION",
        bucket="AVAILABLE",
        amount=Decimal("4.00"),
        payment_id=payment.id,
    )

    db.commit.assert_not_called()

def test_create_agent_commission_returns_none_when_fee_is_zero():
    db = MagicMock()

    payment = MagicMock(spec=Payment)
    payment.id = uuid4()
    payment.state = PaymentStateName.COMPLETED.value
    payment.channel = "AGENT"
    payment.agent_id = uuid4()
    payment.fee_amount = Decimal("0.00")

    db.scalar.side_effect = [payment, None]

    result = create_agent_commission(db, payment.id)

    assert result is None
    db.add.assert_not_called()
    db.flush.assert_not_called()
    db.commit.assert_not_called()

def test_create_agent_commission_does_not_duplicate_existing_commission():
    db = MagicMock()

    payment = MagicMock(spec=Payment)
    payment.id = uuid4()
    payment.state = PaymentStateName.COMPLETED.value
    payment.channel = "AGENT"
    payment.agent_id = uuid4()

    existing_commission = MagicMock()
    existing_commission.payment_id = payment.id

    db.scalar.side_effect = [payment, existing_commission]

    result = create_agent_commission(db, payment.id)

    assert result is existing_commission
    db.add.assert_not_called()
    db.flush.assert_not_called()
    db.commit.assert_not_called()

def test_create_agent_commission_raises_error_when_agent_wallet_not_found():
    db = MagicMock()

    payment = MagicMock(spec=Payment)
    payment.id = uuid4()
    payment.state = PaymentStateName.COMPLETED.value
    payment.channel = "AGENT"
    payment.agent_id = uuid4()
    payment.fee_amount = Decimal("10.00")

    db.scalar.side_effect = [payment, None, None]

    with pytest.raises(ValueError, match="Agent wallet not found."):
        create_agent_commission(db, payment.id)

    db.add.assert_not_called()
    db.flush.assert_not_called()
    db.commit.assert_not_called()

def test_create_agent_commission_returns_none_when_payment_is_refunded():
    db = MagicMock()

    payment = MagicMock(spec=Payment)
    payment.id = uuid4()
    payment.state = PaymentStateName.REFUNDED.value

    db.scalar.return_value = payment

    result = create_agent_commission(db, payment.id)

    assert result is None
    db.add.assert_not_called()
    db.commit.assert_not_called()

def test_create_agent_commission_propagates_ledger_error():
    db = MagicMock()

    payment = MagicMock(spec=Payment)
    payment.id = uuid4()
    payment.state = PaymentStateName.COMPLETED.value
    payment.channel = "AGENT"
    payment.agent_id = uuid4()
    payment.fee_amount = Decimal("10.00")

    wallet = MagicMock(spec=Wallet)
    wallet.id = uuid4()

    db.scalar.side_effect = [payment, None, wallet]

    with patch(
        "src.services.commission_service.record_entry",
        side_effect=RuntimeError("Ledger insertion failed."),
    ), pytest.raises(
        RuntimeError,
        match="Ledger insertion failed.",
    ):
        create_agent_commission(db, payment.id)

    db.add.assert_called_once()
    db.flush.assert_called_once()
    db.commit.assert_not_called()