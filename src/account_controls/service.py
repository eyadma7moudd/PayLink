from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from src.account_controls.ports import (
    AccountControlRepository,
    AccountNotFoundError,
    AccountStatusView,
    DailyAdminStats,
    DailyStatsRepository,
)
from src.events.contracts import AuditPort

CAIRO = ZoneInfo("Africa/Cairo")


class AccountControlService:
    def __init__(
        self,
        *,
        accounts: AccountControlRepository,
        audit: AuditPort,
    ) -> None:
        self._accounts = accounts
        self._audit = audit

    def block_account(
        self,
        *,
        user_id: UUID,
        actor_id: UUID,
        reason: str,
        blocked_until: datetime | None = None,
    ) -> AccountStatusView:
        cleaned_reason = (reason or "").strip()
        if not cleaned_reason:
            raise ValueError("Block reason is required")

        view = self._accounts.block_user(user_id, blocked_until)
        if view is None:
            raise AccountNotFoundError(str(user_id))

        self._audit.record(
            actor_id=actor_id,
            action="ACCOUNT_BLOCKED",
            target_type="user",
            target_id=str(user_id),
            reason=cleaned_reason,
        )
        self._accounts.commit()
        return view

    def unblock_account(
        self,
        *,
        user_id: UUID,
        actor_id: UUID,
        reason: str = "Support unblock",
    ) -> AccountStatusView:
        view = self._accounts.unblock_user(user_id)
        if view is None:
            raise AccountNotFoundError(str(user_id))

        self._audit.record(
            actor_id=actor_id,
            action="ACCOUNT_UNBLOCKED",
            target_type="user",
            target_id=str(user_id),
            reason=(reason or "").strip() or "Support unblock",
        )
        self._accounts.commit()
        return view


class AdminStatsService:
    def __init__(self, stats_repo: DailyStatsRepository) -> None:
        self._repo = stats_repo

    def daily_stats(self, target_date: date | None = None) -> DailyAdminStats:
        day = target_date or datetime.now(CAIRO).date()
        start_local = datetime.combine(day, time.min, tzinfo=CAIRO)
        end_local = start_local + timedelta(days=1)
        return self._repo.get_daily_stats(
            start_at=start_local.astimezone(UTC),
            end_at=end_local.astimezone(UTC),
            date_label=day.isoformat(),
        )
