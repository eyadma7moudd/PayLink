from datetime import UTC, datetime, timedelta

from src.payments.fraud.handlers.base import (
    FraudContext,
    FraudHandler,
    FraudResult,
)


class VelocityHandler(FraudHandler):
    MAX_ATTEMPTS = 5
    WINDOW_SECONDS = 60
    BLOCK_MINUTES = 10

    def check(self, context: FraudContext) -> FraudResult:
        if context.recent_attempts < self.MAX_ATTEMPTS:
            return FraudResult(allowed=True)

        now = context.current_time or datetime.now(UTC)

        return FraudResult(
            allowed=False,
            reason="Too many payment attempts. Account blocked for 10 minutes.",
            block_until=now + timedelta(minutes=self.BLOCK_MINUTES),
        )