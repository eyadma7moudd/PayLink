from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from src.events.contracts import EventEnvelope
from src.payments.events import PaymentCompleted
from src.reconciliation.events import (
    InMemoryReconciliationEventSink,
    ReconciliationEventHandler,
)


def make_payment_event():
    return PaymentCompleted(
        payment_id=uuid4(),
        reference="PL-1",
        customer_id=uuid4(),
        agent_id=None,
        biller_service_id=uuid4(),
        bill_amount=Decimal("100.00"),
        fee_amount=Decimal("2.50"),
        total_amount=Decimal("102.50"),
        occurred_at=datetime(2026, 12, 18, 10, 0, tzinfo=UTC),
    )


def test_handler_normalizes_in_process_payment_event():
    sink = InMemoryReconciliationEventSink()
    ReconciliationEventHandler(sink)(make_payment_event())

    assert len(sink.events) == 1
    assert sink.events[0].event_type == "PaymentCompleted"
    assert sink.events[0].bill_amount == Decimal("100.00")


def test_handler_normalizes_persisted_event_envelope():
    event = make_payment_event()
    sink = InMemoryReconciliationEventSink()
    envelope = EventEnvelope(
        event_type="PaymentCompleted",
        event_id=uuid4(),
        payload={
            "payment_id": str(event.payment_id),
            "reference": event.reference,
            "customer_id": str(event.customer_id),
            "agent_id": None,
            "biller_service_id": str(event.biller_service_id),
            "bill_amount": "100.00",
            "fee_amount": "2.50",
            "total_amount": "102.50",
            "occurred_at": event.occurred_at.isoformat(),
        },
        created_at=event.occurred_at,
    )

    ReconciliationEventHandler(sink)(envelope)

    assert sink.events[0].event_id == envelope.event_id
    assert sink.events[0].payment_id == event.payment_id


def test_sink_ignores_duplicate_event_delivery():
    event = make_payment_event()
    sink = InMemoryReconciliationEventSink()
    handler = ReconciliationEventHandler(sink)

    handler(event)
    handler(event)

    assert len(sink.events) == 1


def test_handler_rejects_unknown_message_types():
    with pytest.raises(TypeError, match="Unsupported reconciliation event"):
        ReconciliationEventHandler(InMemoryReconciliationEventSink())(object())
