from src.reconciliation import worker
from src.reconciliation.events import InMemoryReconciliationEventSink


class FakeBus:
    instance = None

    def __init__(self, session_factory):
        self.handlers = {}
        self.session_factory = session_factory
        FakeBus.instance = self

    def subscribe(self, event_type, handler):
        self.handlers[event_type] = handler

    def consume_pending(self):
        return 2


def test_worker_subscribes_to_both_payment_outcome_events(monkeypatch):
    monkeypatch.setattr(worker, "PostgresEventBus", FakeBus)
    sink = InMemoryReconciliationEventSink()

    processed = worker.run_once(sink)

    assert processed == 2
    assert set(FakeBus.instance.handlers) == {"PaymentCompleted", "PaymentFailed"}
