import logging
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.account_controls.ports import (
    AccountStatusView,
    BillerFailureCount,
    DailyAdminStats,
)
from src.models.biller import Biller
from src.models.biller_service import BillerService
from src.models.commission import Commission
from src.models.payment import Payment
from src.models.user import User

logger = logging.getLogger("paylink.audit.placeholder")


class LoggingAuditAdapter:
    """Placeholder AuditPort until the Audit service's audit.record() is wired."""

    def record(
        self,
        *,
        actor_id: UUID | None,
        action: str,
        target_type: str,
        target_id: str,
        reason: str | None = None,
    ) -> None:
        logger.info(
            "AUDIT action=%s actor=%s target=%s:%s reason=%s",
            action,
            actor_id,
            target_type,
            target_id,
            reason,
        )


class SqlAccountControlRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def block_user(
        self, user_id: UUID, blocked_until: datetime | None
    ) -> AccountStatusView | None:
        user = self._db.get(User, user_id)
        if user is None:
            return None
        user.status = "BLOCKED"
        user.blocked_until = blocked_until
        return AccountStatusView(
            user_id=user.id,
            status=user.status,
            blocked_until=user.blocked_until,
        )

    def unblock_user(self, user_id: UUID) -> AccountStatusView | None:
        user = self._db.get(User, user_id)
        if user is None:
            return None
        user.status = "ACTIVE"
        user.blocked_until = None
        return AccountStatusView(
            user_id=user.id,
            status=user.status,
            blocked_until=user.blocked_until,
        )

    def commit(self) -> None:
        self._db.commit()


class SqlDailyStatsRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_daily_stats(
        self, start_at: datetime, end_at: datetime, date_label: str
    ) -> DailyAdminStats:
        window = (Payment.created_at >= start_at, Payment.created_at < end_at)

        total_payments = (
            self._db.scalar(select(func.count()).select_from(Payment).where(*window))
            or 0
        )
        completed_payments = (
            self._db.scalar(
                select(func.count())
                .select_from(Payment)
                .where(*window, Payment.state == "Completed")
            )
            or 0
        )
        failed_payments = (
            self._db.scalar(
                select(func.count())
                .select_from(Payment)
                .where(*window, Payment.state.in_(("Failed", "Refunded")))
            )
            or 0
        )
        total_fees = self._db.scalar(
            select(func.coalesce(func.sum(Payment.fee_amount), 0)).where(
                *window, Payment.state == "Completed"
            )
        )
        total_commissions = self._db.scalar(
            select(func.coalesce(func.sum(Commission.amount), 0)).where(
                Commission.credited_at >= start_at,
                Commission.credited_at < end_at,
            )
        )

        rows = self._db.execute(
            select(Biller.code, Biller.name, func.count(Payment.id))
            .join(BillerService, BillerService.biller_id == Biller.id)
            .join(Payment, Payment.biller_service_id == BillerService.id)
            .where(*window, Payment.state.in_(("Failed", "Refunded")))
            .group_by(Biller.code, Biller.name)
            .order_by(Biller.code)
        ).all()

        failures_per_biller = [
            BillerFailureCount(
                biller_code=code,
                biller_name=name,
                failed_count=count,
            )
            for code, name, count in rows
        ]

        return DailyAdminStats(
            date=date_label,
            total_payments=int(total_payments),
            completed_payments=int(completed_payments),
            failed_payments=int(failed_payments),
            total_fees_earned=Decimal(total_fees or 0),
            total_commissions_paid=Decimal(total_commissions or 0),
            failures_per_biller=failures_per_biller,
        )
