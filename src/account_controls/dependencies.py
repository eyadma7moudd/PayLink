from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from src.account_controls.adapters import (
    LoggingAuditAdapter,
    SqlAccountControlRepository,
    SqlDailyStatsRepository,
)
from src.account_controls.service import AccountControlService, AdminStatsService
from src.db.session import get_db

DbSession = Annotated[Session, Depends(get_db)]


def get_account_control_service(db: DbSession) -> AccountControlService:
    return AccountControlService(
        accounts=SqlAccountControlRepository(db),
        audit=LoggingAuditAdapter(),  # TODO(audit): wire the Audit module's audit.record()
    )


def get_admin_stats_service(db: DbSession) -> AdminStatsService:
    return AdminStatsService(SqlDailyStatsRepository(db))
