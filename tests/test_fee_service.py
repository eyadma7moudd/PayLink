from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from src.services.fee_service import calculate_service_fee, round_fee
from src.services.fees.strategies import (
    FixedFeeStrategy,
    PercentageFeeStrategy,
    PromotionalFeeStrategy,
    TieredFeeStrategy,
)


def test_fixed_fee_strategy():
    strategy = FixedFeeStrategy({"fee": "2.50"})

    assert strategy.calculate(Decimal("100.00")) == Decimal("2.50")


def test_percentage_fee_strategy():
    strategy = PercentageFeeStrategy({
        "rate": "0.015",
        "minimum": "1.00",
    })

    assert strategy.calculate(Decimal("100.00")) == Decimal("1.50000")


def test_percentage_fee_minimum():
    strategy = PercentageFeeStrategy({
        "rate": "0.015",
        "minimum": "1.00",
    })

    assert strategy.calculate(Decimal("20.00")) == Decimal("1.00")


def test_tiered_fee_up_to_200():
    strategy = TieredFeeStrategy({
        "threshold": "200",
        "lower_fee": "2.00",
        "upper_fee": "4.00",
    })

    assert strategy.calculate(Decimal("200.00")) == Decimal("2.00")


def test_tiered_fee_above_200():
    strategy = TieredFeeStrategy({
        "threshold": "200",
        "lower_fee": "2.00",
        "upper_fee": "4.00",
    })

    assert strategy.calculate(Decimal("201.00")) == Decimal("4.00")


def test_promotional_fee_strategy():
    strategy = PromotionalFeeStrategy({"active": True})

    assert strategy.calculate(Decimal("100.00")) == Decimal("0.00")


def test_inactive_promotional_fee_strategy():
    strategy = PromotionalFeeStrategy({"active": False})

    with pytest.raises(ValueError, match="No active promotion"):
        strategy.calculate(Decimal("100.00"))


def test_invalid_promotional_parameter_type():
    strategy = PromotionalFeeStrategy({"active": "yes"})

    with pytest.raises(TypeError, match="must be a boolean"):
        strategy.calculate(Decimal("100.00"))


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
    assert db.scalar.call_count == 1


def test_calculate_fixed_fee():
    db = MagicMock()
    db.scalar.side_effect = [
        None,
        MagicMock(
            strategy_type="FIXED",
            parameters={"fee": "2.50"},
        ),
    ]

    result = calculate_service_fee(
        db=db,
        biller_id=MagicMock(),
        amount=Decimal("100.00"),
        calculation_date=date(2026, 12, 3),
    )

    assert result == Decimal("2.50")


def test_calculate_percentage_fee():
    db = MagicMock()
    db.scalar.side_effect = [
        None,
        MagicMock(
            strategy_type="PERCENTAGE",
            parameters={"rate": "0.015", "minimum": "1.00"},
        ),
    ]

    result = calculate_service_fee(
        db=db,
        biller_id=MagicMock(),
        amount=Decimal("100.00"),
        calculation_date=date(2026, 12, 3),
    )

    assert result == Decimal("1.50")


def test_calculate_tiered_fee():
    db = MagicMock()
    db.scalar.side_effect = [
        None,
        MagicMock(
            strategy_type="TIERED",
            parameters={
                "threshold": "200",
                "lower_fee": "2.00",
                "upper_fee": "4.00",
            },
        ),
    ]

    result = calculate_service_fee(
        db=db,
        biller_id=MagicMock(),
        amount=Decimal("200.00"),
        calculation_date=date(2026, 12, 3),
    )

    assert result == Decimal("2.00")


def test_missing_fee_rule():
    db = MagicMock()
    db.scalar.side_effect = [None, None]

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