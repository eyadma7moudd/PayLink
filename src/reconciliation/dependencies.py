from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from src.audit import service as audit_service
from src.db.session import get_db
from src.payments.settlement_query import SqlSettlementPaymentReader
from src.reconciliation.repositories import (
    SqlAlchemyReconciliationDifferenceRepository,
    SqlAlchemyReconciliationReportRepository,
    SqlAlchemySettlementFileRepository,
    SqlAlchemySettlementRecordRepository,
)
from src.reconciliation.service import ReconciliationService

DbSession = Annotated[Session, Depends(get_db)]


class SqlAuditAdapter:
    def __init__(self, db: Session) -> None:
        self._db = db

    def record(
        self,
        *,
        actor_id,
        action: str,
        target_type: str,
        target_id: str,
        reason: str | None = None,
    ) -> None:
        audit_service.record(
            self._db,
            action=action,
            entity_type=target_type,
            entity_id=target_id,
            actor_id=actor_id,
            details={"reason": reason} if reason else None,
        )


def get_reconciliation_service(db: DbSession) -> ReconciliationService:
    return ReconciliationService(
        files=SqlAlchemySettlementFileRepository(db),
        records=SqlAlchemySettlementRecordRepository(db),
        reports=SqlAlchemyReconciliationReportRepository(db),
        differences=SqlAlchemyReconciliationDifferenceRepository(db),
        payments=SqlSettlementPaymentReader(db),
        audit=SqlAuditAdapter(db),
        flush=db.flush,
        commit=db.commit,
        rollback=db.rollback,
    )
