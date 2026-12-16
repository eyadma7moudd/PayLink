from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from src.events.bus import InMemoryEventBus
from src.events.contracts import serialize_event
from src.payments.events import PaymentCompleted


def test_serialize_event_converts_uuid_decimal_datetime():
    event = PaymentCompleted(
        payment_id=uuid4(),
        reference="PL-20261216-ABCD1234",
        customer_id=uuid4(),
        agent_id=None,
        biller_service_id=uuid4(),
        bill_amount=Decimal("100.00"),
        fee_amount=Decimal("2.50"),
        total_amount=Decimal("102.50"),
        occurred_at=datetime(2026, 12, 16, 12, 0, tzinfo=UTC),
    )

    event_type, payload = serialize_event(event)

    assert event_type == "PaymentCompleted"
    assert payload["reference"] == "PL-20261216-ABCD1234"
    assert payload["total_amount"] == "102.50"
    assert isinstance(payload["payment_id"], str)


def test_in_memory_bus_isolates_subscriber_failures():
    bus = InMemoryEventBus()
    received: list[str] = []

    def broken_handler(event):
        raise RuntimeError("SMS gateway crashed")

    def healthy_handler(event):
        received.append(event.reference)

    bus.subscribe(PaymentCompleted, broken_handler)
    bus.subscribe("PaymentCompleted", healthy_handler)

    event = PaymentCompleted(
        payment_id=uuid4(),
        reference="PL-1",
        customer_id=uuid4(),
        agent_id=None,
        biller_service_id=uuid4(),
        bill_amount=Decimal("50.00"),
        fee_amount=Decimal("2.50"),
        total_amount=Decimal("52.50"),
        occurred_at=datetime.now(UTC),
    )
    bus.publish(event)

    assert received == ["PL-1"]
