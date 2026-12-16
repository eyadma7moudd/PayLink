from decimal import Decimal

from src.services.fees.strategies.base import FeeStrategy


class PercentageFeeStrategy(FeeStrategy):
    """Calculates a percentage-based fee with a minimum."""

    def calculate(self, amount: Decimal) -> Decimal:
        rate = self.parameters.get("rate")
        minimum = self.parameters.get("minimum")

        if rate is None or minimum is None:
            raise ValueError(
                "Percentage fee requires 'rate' and 'minimum' parameters."
            )

        fee = amount * Decimal(str(rate))
        return max(fee, Decimal(str(minimum)))
