from decimal import Decimal

from src.payments.fraud.handlers.base import FraudContext, FraudHandler, FraudResult


class DailyLimitHandler(FraudHandler):
    BASIC_LIMIT = Decimal("5000.00")
    VERIFIED_LIMIT = Decimal("30000.00")

    def check(self, context: FraudContext) -> FraudResult:
        if context.verification_level == "Verified":
            daily_limit = self.VERIFIED_LIMIT
        else:
            daily_limit = self.BASIC_LIMIT

        new_daily_total = context.daily_total + context.total_amount

        if new_daily_total > daily_limit:
            return FraudResult(
                allowed=False,
                reason="Daily payment limit exceeded",
            )

        return FraudResult(allowed=True)