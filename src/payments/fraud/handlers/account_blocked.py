from datetime import UTC, datetime

from src.payments.fraud.handlers.base import FraudContext, FraudHandler, FraudResult


class AccountBlockedHandler(FraudHandler):
    def check(self, context: FraudContext) -> FraudResult:
        if context.blocked_until is None:
            return FraudResult(allowed=True)

        now = context.current_time or datetime.now(UTC)

        if now < context.blocked_until:
            return FraudResult(
                allowed=False,
                reason="Account is temporarily blocked",
            )

        return FraudResult(allowed=True)