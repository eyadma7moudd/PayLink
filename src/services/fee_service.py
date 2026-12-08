from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.fee_rule import FeeRule
from src.models.promotion import Promotion


def round_fee(amount: Decimal) -> Decimal:
    return amount.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

class FixedFeeStrategy:
    def calculate(self, amount: Decimal) -> Decimal:
        return Decimal("2.50")


class PercentageFeeStrategy:
    def calculate(self, amount: Decimal) -> Decimal:
        fee = amount * Decimal("0.015")
        return max(fee, Decimal("1.00"))


class TieredFeeStrategy:
    def calculate(self, amount: Decimal) -> Decimal:
        if amount <= Decimal("200.00"):
            return Decimal("2.00")

        return Decimal("4.00")

def calculate_service_fee(
    db: Session,
    biller_id: UUID,
    amount: Decimal,
    calculation_date: date | None = None,
) -> Decimal:

    if calculation_date is None:
        calculation_date = date.today()

    # Step 1: Check for an active promotion
    active_promotion = db.scalar(
        select(Promotion.id).where(
            Promotion.biller_id == biller_id,
            Promotion.start_date <= calculation_date,
            Promotion.end_date >= calculation_date,
        ).limit(1)
    )

    if active_promotion is not None:
        return Decimal("0.00")

    # Step 2: Retrieve the fee rule
    fee_rule = db.scalar(
        select(FeeRule).where(
            FeeRule.biller_id == biller_id
        )
    )

    if fee_rule is None:
        raise ValueError("No fee rule found for this biller.")

    # Step 3: Select the appropriate strategy
    strategies = {
        "FIXED": FixedFeeStrategy(),
        "PERCENTAGE": PercentageFeeStrategy(),
        "TIERED": TieredFeeStrategy(),
    }

    strategy = strategies.get(fee_rule.strategy_type)

    if strategy is None:
        raise ValueError(
            f"Unknown fee strategy: {fee_rule.strategy_type}"
        )

    # Step 4: Calculate and round the fee
    fee = strategy.calculate(amount)

    return round_fee(fee)