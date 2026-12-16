"""Agreed cross-module event contracts and shared audit protocol."""

from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID


def _json_safe(value: Any) -> Any:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def serialize_event(event: object) -> tuple[str, dict[str, Any]]:
    """Convert a domain event dataclass or object into (event_type, json_payload)."""
    event_type = type(event).__name__
    if is_dataclass(event) and not isinstance(event, type):
        raw = asdict(event)
    elif hasattr(event, "__dict__"):
        raw = dict(vars(event))
    else:
        raise TypeError(f"Unsupported event object: {event!r}")
    return event_type, _json_safe(raw)


@dataclass(frozen=True)
class EventEnvelope:
    event_type: str
    payload: dict[str, Any]
    event_id: UUID | None = None
    created_at: datetime | None = None


@dataclass(frozen=True)
class LedgerMovementEvent:
    wallet_id: UUID
    user_id: UUID
    entry_type: str
    amount: Decimal
    reference: str
    occurred_at: datetime
    payment_id: UUID | None = None


@dataclass(frozen=True)
class BillerCallbackReceivedEvent:
    provider: str
    reference: str
    status: str
    is_duplicate: bool
    received_at: datetime


class AuditPort(Protocol):
    """Contract for the Audit module's audit.record() helper."""

    def record(
        self,
        *,
        actor_id: UUID | None,
        action: str,
        target_type: str,
        target_id: str,
        reason: str | None = None,
    ) -> None: ...
