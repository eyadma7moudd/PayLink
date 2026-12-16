from decimal import Decimal

from src.services.fees.strategies.base import FeeStrategy


class FixedFeeStrategy(FeeStrategy):
    """Calculates a fixed service fee."""

    def calculate(self, amount: Decimal) -> Decimal:
        fee = self.parameters.get("fee")

        if fee is None:
            raise ValueError("Fixed fee parameter 'fee' is required.")

        return Decimal(str(fee))
