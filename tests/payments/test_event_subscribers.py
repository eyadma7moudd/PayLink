import logging
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from src.payments import event_subscribers
from src.payments.wallet_events import (
    CommissionCredited,
    FundsCaptured,
    FundsHeld,
    FundsReleased,
    WalletCredited,
    WalletDebited,
)


@pytest.fixture(autouse=True)
def capture_info_logs(caplog):
    caplog.set_level(logging.INFO)


def test_handle_wallet_credited(caplog):
    event = WalletCredited(
        wallet_id=uuid4(),
        amount=Decimal(100),
        occurred_at=datetime.now(UTC),
        reference="TOPUP-1",
    )

    event_subscribers.handle_wallet_credited(event)

    assert f"Wallet {event.wallet_id} credited with 100" in caplog.text


def test_handle_wallet_debited(caplog):
    event = WalletDebited(
        wallet_id=uuid4(),
        amount=Decimal(50),
        occurred_at=datetime.now(UTC),
        reference="PAYMENT-1",
    )

    event_subscribers.handle_wallet_debited(event)

    assert f"Wallet {event.wallet_id} debited with 50" in caplog.text


def test_handle_funds_held(caplog):
    event = FundsHeld(
        wallet_id=uuid4(),
        amount=Decimal(50),
        occurred_at=datetime.now(UTC),
        payment_id=uuid4(),
    )

    event_subscribers.handle_funds_held(event)

    assert f"Funds held for payment {event.payment_id}" in caplog.text


def test_handle_funds_released(caplog):
    event = FundsReleased(
        wallet_id=uuid4(),
        amount=Decimal(50),
        occurred_at=datetime.now(UTC),
        payment_id=uuid4(),
    )

    event_subscribers.handle_funds_released(event)

    assert f"Funds released for payment {event.payment_id}" in caplog.text


def test_handle_funds_captured(caplog):
    event = FundsCaptured(
        wallet_id=uuid4(),
        amount=Decimal(50),
        occurred_at=datetime.now(UTC),
        payment_id=uuid4(),
    )

    event_subscribers.handle_funds_captured(event)

    assert f"Funds captured for payment {event.payment_id}" in caplog.text


def test_handle_commission_credited(caplog):
    event = CommissionCredited(
        wallet_id=uuid4(),
        amount=Decimal(20),
        occurred_at=datetime.now(UTC),
        payment_id=uuid4(),
        agent_id=uuid4(),
    )

    event_subscribers.handle_commission_credited(event)

    assert f"Commission credited for payment {event.payment_id}" in caplog.text