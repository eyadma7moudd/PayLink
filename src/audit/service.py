from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from src.models.audit_log import AuditLog


def record(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | UUID | None = None,
    actor_id: UUID | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Add an audit record to the current database transaction."""
    audit_log = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        details=details,
    )

    db.add(audit_log)
    db.flush()

    return audit_log