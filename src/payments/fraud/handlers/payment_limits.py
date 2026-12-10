from src.payments.fraud.handlers.base import FraudContext, FraudHandler, FraudResult


class PaymentLimitsHandler(FraudHandler):
    def check(self, context: FraudContext) -> FraudResult:
        limits = context.limits

        if context.bill_amount < limits.min_amount:
            return FraudResult(
                allowed=False,
                reason=f"Payment amount is below the minimum limit of {limits.min_amount} EGP",
            )

        if context.bill_amount > limits.max_amount:
            return FraudResult(
                allowed=False,
                reason=f"Payment amount exceeds the maximum limit of {limits.max_amount} EGP",
            )

        return FraudResult(allowed=True)