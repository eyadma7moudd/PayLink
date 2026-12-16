from decimal import Decimal

from src.services.fees.strategies.base import FeeStrategy


class PromotionalFeeStrategy(FeeStrategy):
    """Applies a zero fee when a promotion is active."""

    def calculate(self, amount: Decimal) -> Decimal:
        is_active = self.parameters.get("active", False)

        if not isinstance(is_active, bool):
            raise TypeError("'active' must be a boolean.")

        if is_active:
            return Decimal("0.00")

        raise ValueError("No active promotion is available.")