from datetime import UTC, datetime, timedelta

from src.payments.fraud.handlers.base import FraudContext, FraudHandler, FraudResult


class VelocityHandler(FraudHandler):
    def check(self, context: FraudContext) -> FraudResult:
        limits = context.limits

        if context.recent_attempts < limits.velocity_max_attempts:
            return FraudResult(allowed=True)

        now = context.current_time or datetime.now(UTC)

        return FraudResult(
            allowed=False,
            reason=(
                "Too many payment attempts. "
                f"Account blocked for {limits.velocity_block_minutes} minutes."
            ),
            block_until=now + timedelta(minutes=limits.velocity_block_minutes),
        )