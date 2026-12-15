from dataclasses import dataclass

from src.payments.event_publisher import InMemoryEventPublisher


@dataclass
class SampleEvent:
    message: str


def test_publish_notifies_subscriber():
    publisher = InMemoryEventPublisher()
    received_events = []

    def subscriber(event):
        received_events.append(event)

    publisher.subscribe(SampleEvent, subscriber)

    event = SampleEvent(message="Hello")
    publisher.publish(event)

    assert received_events == [event]


def test_publish_notifies_multiple_subscribers():
    publisher = InMemoryEventPublisher()

    subscriber_one_events = []
    subscriber_two_events = []

    publisher.subscribe(SampleEvent, subscriber_one_events.append)
    publisher.subscribe(SampleEvent, subscriber_two_events.append)

    event = SampleEvent(message="Payment completed")
    publisher.publish(event)

    assert subscriber_one_events == [event]
    assert subscriber_two_events == [event]


def test_publish_without_subscribers():
    publisher = InMemoryEventPublisher()

    event = SampleEvent(message="No subscribers")

    publisher.publish(event)