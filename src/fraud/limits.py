from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class FraudLimits:
    """Defaults match the brief. Real values come from config_settings (FR-24)."""

    min_amount: Decimal = Decimal("5.00")
    max_amount: Decimal = Decimal("10000.00")
    basic_daily_limit: Decimal = Decimal("5000.00")
    verified_daily_limit: Decimal = Decimal("30000.00")
    velocity_max_attempts: int = 5
    velocity_window_seconds: int = 60
    velocity_block_minutes: int = 10