"""Event contracts shared by the payment publisher and Member 4 consumers."""
from collections import defaultdict
from collections.abc import Callable
from typing import Any

PAYMENT_FINALIZED = "payment.finalized.v1"

class LocalEventBus:
    """In-process adapter for unit tests; production adapter is RabbitMQ."""
    def __init__(self) -> None:
        self._subscribers: dict[str, list[Callable[[dict[str, Any]], None]]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: Callable[[dict[str, Any]], None]) -> None:
        self._subscribers[event_name].append(handler)

    def publish(self, event_name: str, payload: dict[str, Any]) -> None:
        for handler in tuple(self._subscribers[event_name]):
            handler(payload)
