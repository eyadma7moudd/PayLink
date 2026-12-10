from src.payments.fraud.handlers.base import FraudContext, FraudHandler, FraudResult


class DailyLimitHandler(FraudHandler):
    def check(self, context: FraudContext) -> FraudResult:
        limits = context.limits

        if context.verification_level.upper() == "VERIFIED":
            daily_limit = limits.verified_daily_limit
        else:
            daily_limit = limits.basic_daily_limit

        if context.daily_total + context.total_amount > daily_limit:
            return FraudResult(
                allowed=False,
                reason=f"Daily payment limit of {daily_limit} EGP exceeded",
            )

        return FraudResult(allowed=True)