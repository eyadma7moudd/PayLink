"""Shared publish/subscribe event bus (in-memory and PostgreSQL-backed)."""

import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.events.contracts import EventEnvelope, serialize_event
from src.models.domain_event import DomainEventRecord

logger = logging.getLogger("paylink.event_bus")

EventHandler = Callable[[Any], None]


class EventBus(Protocol):
    def subscribe(self, event_type: type | str, handler: EventHandler) -> None: ...

    def publish(self, event: object) -> None: ...


class InMemoryEventBus:
    """Synchronous in-process event bus for tests and single-process runs."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)

    @staticmethod
    def _key(event_type: type | str) -> str:
        return event_type if isinstance(event_type, str) else event_type.__name__

    def subscribe(self, event_type: type | str, handler: EventHandler) -> None:
        self._subscribers[self._key(event_type)].append(handler)

    def publish(self, event: object) -> None:
        event_type, payload = serialize_event(event)
        for handler in self._subscribers.get(event_type, ()):
            try:
                handler(event)
            except Exception:
                # Downstream failures (e.g., notifications) must never break the publisher
                logger.exception(
                    "Event handler %s failed for %s (%s)",
                    getattr(handler, "__name__", repr(handler)),
                    event_type,
                    payload,
                )


class PostgresEventBus:
    """PostgreSQL-backed event bus for split services in Docker Compose.

    Publishers persist events into ``domain_events``. Separate worker containers
    (e.g. Notifications or Reconciliation) poll and dispatch pending events.
    """

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)

    @staticmethod
    def _key(event_type: type | str) -> str:
        return event_type if isinstance(event_type, str) else event_type.__name__

    def subscribe(self, event_type: type | str, handler: EventHandler) -> None:
        self._subscribers[self._key(event_type)].append(handler)

    def publish(self, event: object) -> None:
        event_type, payload = serialize_event(event)
        with self._session_factory() as db:
            db.add(
                DomainEventRecord(
                    event_type=event_type,
                    payload=payload,
                    status="PENDING",
                )
            )
            db.commit()

    def consume_pending(self, batch_size: int = 50) -> int:
        """Fetch and dispatch pending events to registered subscribers."""
        processed = 0
        with self._session_factory() as db:
            rows = list(
                db.scalars(
                    select(DomainEventRecord)
                    .where(DomainEventRecord.status == "PENDING")
                    .order_by(DomainEventRecord.created_at)
                    .limit(batch_size)
                    .with_for_update(skip_locked=True)
                )
            )
            for row in rows:
                envelope = EventEnvelope(
                    event_type=row.event_type,
                    payload=row.payload,
                    event_id=row.id,
                    created_at=row.created_at,
                )
                handlers = self._subscribers.get(row.event_type, ())
                failed = False
                for handler in handlers:
                    try:
                        handler(envelope)
                    except Exception:
                        failed = True
                        logger.exception(
                            "Subscriber failed for event %s (%s)",
                            row.event_type,
                            row.id,
                        )
                row.status = "FAILED" if failed else "PROCESSED"
                row.processed_at = datetime.now(UTC)
                processed += 1
            db.commit()
        return processed


default_event_bus = InMemoryEventBus()


def subscribe(event_type: type | str, handler: EventHandler) -> None:
    """Register a handler on the shared default event bus."""
    default_event_bus.subscribe(event_type, handler)


def publish(event: object) -> None:
    """Publish an event to the shared default event bus."""
    default_event_bus.publish(event)
