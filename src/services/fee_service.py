from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.fee_rule import FeeRule
from src.models.promotion import Promotion
from src.services.fees.strategies import (
    FixedFeeStrategy,
    PercentageFeeStrategy,
    PromotionalFeeStrategy,
    TieredFeeStrategy,
)


def round_fee(amount: Decimal) -> Decimal:
    return amount.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


def calculate_service_fee(
    db: Session,
    biller_id: UUID,
    amount: Decimal,
    calculation_date: date | None = None,
) -> Decimal:
    if calculation_date is None:
        calculation_date = date.today()

    # Check whether the biller has an active promotion.
    active_promotion = db.scalar(
        select(Promotion.id).where(
            Promotion.biller_id == biller_id,
            Promotion.start_date <= calculation_date,
            Promotion.end_date >= calculation_date,
        ).limit(1)
    )

    if active_promotion is not None:
        strategy = PromotionalFeeStrategy({"active": True})
        return round_fee(strategy.calculate(amount))

    # Retrieve the configured fee rule.
    fee_rule = db.scalar(
        select(FeeRule).where(FeeRule.biller_id == biller_id)
    )

    if fee_rule is None:
        raise ValueError("No fee rule found for this biller.")

    strategies = {
        "FIXED": FixedFeeStrategy,
        "PERCENTAGE": PercentageFeeStrategy,
        "TIERED": TieredFeeStrategy,
    }

    strategy_class = strategies.get(fee_rule.strategy_type)

    if strategy_class is None:
        raise ValueError(
            f"Unknown fee strategy: {fee_rule.strategy_type}"
        )

    strategy = strategy_class(fee_rule.parameters)
    return round_fee(strategy.calculate(amount))