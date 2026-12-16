"""Event contracts and observer for reconciliation payment outcomes."""

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from src.events.contracts import EventEnvelope
from src.payments.events import PaymentCompleted, PaymentFailed, PaymentOutcome

logger = logging.getLogger("paylink.reconciliation.events")


@dataclass(frozen=True)
class ReconciliationPaymentEvent:
    event_type: str
    payment_id: UUID
    reference: str
    biller_service_id: UUID
    bill_amount: Decimal
    fee_amount: Decimal
    total_amount: Decimal
    occurred_at: datetime
    event_id: UUID | None = None
    reason: str | None = None


class ReconciliationEventSink(Protocol):
    def accept(self, event: ReconciliationPaymentEvent) -> None: ...


class InMemoryReconciliationEventSink:
    """Idempotent sink useful for worker tests and local development."""

    def __init__(self) -> None:
        self.events: list[ReconciliationPaymentEvent] = []
        self._keys: set[tuple[str, UUID | None, UUID]] = set()

    def accept(self, event: ReconciliationPaymentEvent) -> None:
        key = (event.event_type, event.event_id, event.payment_id)
        if key in self._keys:
            return
        self._keys.add(key)
        self.events.append(event)


class LoggingReconciliationEventSink:
    def accept(self, event: ReconciliationPaymentEvent) -> None:
        logger.info(
            "reconciliation received %s for payment %s (%s)",
            event.event_type,
            event.payment_id,
            event.reference,
        )


class ReconciliationEventHandler:
    """Normalize payment events before handing them to reconciliation."""

    def __init__(self, sink: ReconciliationEventSink) -> None:
        self._sink = sink

    def __call__(self, message: object) -> None:
        self._sink.accept(self._normalize(message))

    @staticmethod
    def _normalize(message: object) -> ReconciliationPaymentEvent:
        if isinstance(message, EventEnvelope):
            return ReconciliationEventHandler._from_envelope(message)
        if isinstance(message, PaymentCompleted | PaymentFailed):
            return ReconciliationEventHandler._from_outcome(message)
        raise TypeError(f"Unsupported reconciliation event: {message!r}")

    @staticmethod
    def _from_outcome(
        event: PaymentOutcome,
    ) -> ReconciliationPaymentEvent:
        return ReconciliationPaymentEvent(
            event_type=type(event).__name__,
            payment_id=event.payment_id,
            reference=event.reference,
            biller_service_id=event.biller_service_id,
            bill_amount=event.bill_amount,
            fee_amount=event.fee_amount,
            total_amount=event.total_amount,
            occurred_at=event.occurred_at,
            reason=getattr(event, "reason", None),
        )

    @staticmethod
    def _from_envelope(
        envelope: EventEnvelope,
    ) -> ReconciliationPaymentEvent:
        payload = envelope.payload
        return ReconciliationPaymentEvent(
            event_type=envelope.event_type,
            payment_id=UUID(payload["payment_id"]),
            reference=payload["reference"],
            biller_service_id=UUID(payload["biller_service_id"]),
            bill_amount=Decimal(payload["bill_amount"]),
            fee_amount=Decimal(payload["fee_amount"]),
            total_amount=Decimal(payload["total_amount"]),
            occurred_at=datetime.fromisoformat(payload["occurred_at"]),
            event_id=envelope.event_id,
            reason=payload.get("reason"),
        )
