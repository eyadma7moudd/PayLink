from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from src.services.fee_service import (
    FixedFeeStrategy,
    PercentageFeeStrategy,
    TieredFeeStrategy,
    calculate_service_fee,
    round_fee,
)


def test_fixed_fee_strategy():
    strategy = FixedFeeStrategy()

    result = strategy.calculate(Decimal("100.00"))

    assert result == Decimal("2.50")

def test_percentage_fee_strategy():
    strategy = PercentageFeeStrategy()

    result = strategy.calculate(Decimal("100.00"))

    assert result == Decimal("1.50000")

def test_percentage_fee_minimum():
    strategy = PercentageFeeStrategy()

    result = strategy.calculate(Decimal("20.00"))

    assert result == Decimal("1.00")

def test_tiered_fee_up_to_200():
    strategy = TieredFeeStrategy()

    result = strategy.calculate(Decimal("200.00"))

    assert result == Decimal("2.00")


def test_tiered_fee_above_200():
    strategy = TieredFeeStrategy()

    result = strategy.calculate(Decimal("201.00"))

    assert result == Decimal("4.00")

def test_round_fee():
    assert round_fee(Decimal("2.345")) == Decimal("2.35")
    assert round_fee(Decimal("2.344")) == Decimal("2.34")

def test_active_promotion_returns_zero_fee():
    db = MagicMock()

    db.scalar.return_value = 1

    result = calculate_service_fee(
        db=db,
        biller_id=MagicMock(),
        amount=Decimal("100.00"),
        calculation_date=date(2026, 12, 3),
    )

    assert result == Decimal("0.00")

    # Make sure the fee rule was never queried.
    assert db.scalar.call_count == 1

def test_calculate_fixed_fee():
    db = MagicMock()

    # First query: no active promotion.
    # Second query: return a fixed fee rule.
    db.scalar.side_effect = [
        None,
        MagicMock(strategy_type="FIXED"),
    ]

    result = calculate_service_fee(
        db=db,
        biller_id=MagicMock(),
        amount=Decimal("100.00"),
        calculation_date=date(2026, 12, 3),
    )

    assert result == Decimal("2.50")
    assert db.scalar.call_count == 2

def test_calculate_percentage_fee():
    db = MagicMock()

    db.scalar.side_effect = [
        None,
        MagicMock(strategy_type="PERCENTAGE"),
    ]

    result = calculate_service_fee(
        db=db,
        biller_id=MagicMock(),
        amount=Decimal("100.00"),
        calculation_date=date(2026, 12, 3),
    )

    assert result == Decimal("1.50")
    assert db.scalar.call_count == 2

def test_calculate_tiered_fee():
    db = MagicMock()

    db.scalar.side_effect = [
        None,
        MagicMock(strategy_type="TIERED"),
    ]

    result = calculate_service_fee(
        db=db,
        biller_id=MagicMock(),
        amount=Decimal("200.00"),
        calculation_date=date(2026, 12, 3),
    )

    assert result == Decimal("2.00")
    assert db.scalar.call_count == 2

def test_missing_fee_rule():
    db = MagicMock()

    db.scalar.side_effect = [
        None,  # No active promotion
        None,  # No fee rule
    ]

    with pytest.raises(ValueError, match="No fee rule found"):
        calculate_service_fee(
            db=db,
            biller_id=MagicMock(),
            amount=Decimal("100.00"),
            calculation_date=date(2026, 12, 3),
        )

def test_unknown_fee_strategy():
    db = MagicMock()

    db.scalar.side_effect = [
        None,
        MagicMock(strategy_type="UNKNOWN"),
    ]

    with pytest.raises(ValueError, match="Unknown fee strategy"):
        calculate_service_fee(
            db=db,
            biller_id=MagicMock(),
            amount=Decimal("100.00"),
            calculation_date=date(2026, 12, 3),
        )