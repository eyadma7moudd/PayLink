from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.models.audit_log import AuditLog


def get_audit_logs(
    db: Session,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AuditLog], int]:
    """Retrieve audit logs ordered by newest first, with total count."""

    total = db.scalar(
        select(func.count()).select_from(AuditLog)
    ) or 0

    statement = (
        select(AuditLog)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .offset(offset)
    )

    logs = list(db.scalars(statement).all())

    return logs, total


def get_audit_log_by_id(
    db: Session,
    audit_id: UUID,
) -> AuditLog | None:
    """Retrieve one audit log by its UUID."""

    return db.get(AuditLog, audit_id)