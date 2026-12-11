from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from src.payments.fraud.limits import FraudLimits


@dataclass
class FraudContext:
    customer_id: UUID
    bill_amount: Decimal
    total_amount: Decimal
    daily_total: Decimal = Decimal("0.00")
    verification_level: str = "BASIC"
    recent_attempts: int = 0
    blocked_until: datetime | None = None
    current_time: datetime | None = None
    limits: FraudLimits = field(default_factory=FraudLimits)

@dataclass
class FraudResult:
    allowed: bool
    reason: str | None = None
    block_until: datetime | None = None


class FraudHandler(ABC):
    def __init__(self):
        self._next_handler: FraudHandler | None = None

    def set_next(self, handler: "FraudHandler") -> "FraudHandler":
        self._next_handler = handler
        return handler

    def handle(self, context: FraudContext) -> FraudResult:
        result = self.check(context)

        if not result.allowed:
            return result

        if self._next_handler:
            return self._next_handler.handle(context)

        return FraudResult(allowed=True)

    @abstractmethod
    def check(self, context: FraudContext) -> FraudResult:
        raise NotImplementedError
