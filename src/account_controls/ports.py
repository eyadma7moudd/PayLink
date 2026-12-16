"""Ports for Account Controls (FR-21) and Daily Admin Statistics (FR-28)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID


class AccountNotFoundError(Exception):
    pass


@dataclass(frozen=True)
class AccountStatusView:
    user_id: UUID
    status: str
    blocked_until: datetime | None


@dataclass(frozen=True)
class BillerFailureCount:
    biller_code: str
    biller_name: str
    failed_count: int


@dataclass(frozen=True)
class DailyAdminStats:
    date: str
    total_payments: int
    completed_payments: int
    failed_payments: int
    total_fees_earned: Decimal
    total_commissions_paid: Decimal
    failures_per_biller: list[BillerFailureCount]


class AccountControlRepository(Protocol):
    def block_user(
        self, user_id: UUID, blocked_until: datetime | None
    ) -> AccountStatusView | None: ...

    def unblock_user(self, user_id: UUID) -> AccountStatusView | None: ...

    def commit(self) -> None: ...


class DailyStatsRepository(Protocol):
    def get_daily_stats(
        self, start_at: datetime, end_at: datetime, date_label: str
    ) -> DailyAdminStats: ...
