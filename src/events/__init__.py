"""Shared event-bus package used across PayLink modules and split services."""

from src.events.bus import (
    EventBus,
    InMemoryEventBus,
    PostgresEventBus,
    default_event_bus,
    publish,
    subscribe,
)
from src.events.contracts import (
    AuditPort,
    BillerCallbackReceivedEvent,
    EventEnvelope,
    LedgerMovementEvent,
    serialize_event,
)

__all__ = [
    "AuditPort",
    "BillerCallbackReceivedEvent",
    "EventBus",
    "EventEnvelope",
    "InMemoryEventBus",
    "LedgerMovementEvent",
    "PostgresEventBus",
    "default_event_bus",
    "publish",
    "serialize_event",
    "subscribe",
]
