from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from src.api.dependencies import require_admin
from src.audit import repository
from src.audit.schemas import (
    AuditLogListResponse,
    AuditLogResponse,
)
from src.db.session import get_db
from src.models.user import User

router = APIRouter(
    prefix="/admin/audit",
    tags=["Admin Audit Logs"],
)


@router.get(
    "",
    response_model=AuditLogListResponse,
)
def get_audit_logs(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    logs, total = repository.get_audit_logs(
        db=db,
        limit=limit,
        offset=offset,
    )

    return {
        "items": logs,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get(
    "/{audit_id}",
    response_model=AuditLogResponse,
)
def get_audit_log(
    audit_id: UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    audit_log = repository.get_audit_log_by_id(
        db=db,
        audit_id=audit_id,
    )

    if audit_log is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audit log not found.",
        )

    return audit_log