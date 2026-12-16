from types import SimpleNamespace
from unittest.mock import Mock

from src.payments import event_dispatch


def test_queue_event():
    db = SimpleNamespace(info={})
    domain_event = object()

    event_dispatch.queue_event(db, domain_event)

    assert db.info["pending_events"] == [domain_event]


def test_publish_pending_events_after_commit(monkeypatch):
    db = SimpleNamespace(info={})
    domain_event = object()

    db.info["pending_events"] = [domain_event]

    mock_publisher = Mock()
    monkeypatch.setattr(event_dispatch, "publisher", mock_publisher)

    event_dispatch.publish_pending_events(db)

    mock_publisher.publish.assert_called_once_with(domain_event)
    assert "pending_events" not in db.info


def test_publish_pending_events_with_empty_queue(monkeypatch):
    db = SimpleNamespace(info={})

    mock_publisher = Mock()
    monkeypatch.setattr(event_dispatch, "publisher", mock_publisher)

    event_dispatch.publish_pending_events(db)

    mock_publisher.publish.assert_not_called()


def test_discard_pending_events_after_rollback():
    db = SimpleNamespace(info={})
    domain_event = object()

    db.info["pending_events"] = [domain_event]

    event_dispatch.discard_pending_events(db)

    assert "pending_events" not in db.info


def test_discard_pending_events_with_empty_queue():
    db = SimpleNamespace(info={})

    event_dispatch.discard_pending_events(db)

    assert "pending_events" not in db.info