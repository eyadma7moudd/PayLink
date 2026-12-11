"""Append-only audit helper for admin actions and payment-module integration."""
from sqlalchemy.orm import Session
from src.member4.models import AuditLog


def record_audit_event(db: Session, *, actor_id: str, action: str, entity_type: str,
                       entity_reference: str, outcome: str, details: dict | None = None) -> AuditLog:
    row = AuditLog(actor_id=actor_id, action=action, entity_type=entity_type,
                   entity_reference=entity_reference, outcome=outcome, details=details or {})
    db.add(row)
    db.flush()
    return row
