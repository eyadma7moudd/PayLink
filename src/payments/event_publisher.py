from collections import defaultdict
from collections.abc import Callable

from src.payments.ports import EventPublisher


class InMemoryEventPublisher(EventPublisher):
    def __init__(self):
        self._subscribers = defaultdict(list)

    def subscribe(self, event_type: type, handler: Callable):
        self._subscribers[event_type].append(handler)

    def publish(self, event: object):
        event_type = type(event)

        for handler in self._subscribers[event_type]:
            handler(event)