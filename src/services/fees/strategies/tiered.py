from decimal import Decimal

from src.services.fees.strategies.base import FeeStrategy


class TieredFeeStrategy(FeeStrategy):
    """Calculates a fee based on an amount threshold."""

    def calculate(self, amount: Decimal) -> Decimal:
        threshold = self.parameters.get("threshold")
        lower_fee = self.parameters.get("lower_fee")
        upper_fee = self.parameters.get("upper_fee")

        if threshold is None or lower_fee is None or upper_fee is None:
            raise ValueError(
                "Tiered fee requires 'threshold', 'lower_fee', "
                "and 'upper_fee' parameters."
            )

        if amount <= Decimal(str(threshold)):
            return Decimal(str(lower_fee))

        return Decimal(str(upper_fee))
