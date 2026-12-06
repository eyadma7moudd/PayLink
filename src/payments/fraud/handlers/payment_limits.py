from decimal import Decimal

from src.payments.fraud.handlers.base import FraudContext, FraudHandler, FraudResult


class PaymentLimitsHandler(FraudHandler):
    MIN_AMOUNT = Decimal("5.00")
    MAX_AMOUNT = Decimal("10000.00")

    def check(self, context: FraudContext) -> FraudResult:
        if context.bill_amount < self.MIN_AMOUNT:
            return FraudResult(
                allowed=False,
                reason="Payment amount is below the minimum limit",
            )

        if context.bill_amount > self.MAX_AMOUNT:
            return FraudResult(
                allowed=False,
                reason="Payment amount exceeds the maximum limit",
            )

        return FraudResult(allowed=True)