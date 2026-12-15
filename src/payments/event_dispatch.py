from sqlalchemy import event
from sqlalchemy.orm import Session

from src.payments.event_setup import create_event_publisher

publisher = create_event_publisher()


def queue_event(db: Session, domain_event: object):
    """Queue an event until the current transaction commits."""
    db.info.setdefault("pending_events", []).append(domain_event)


@event.listens_for(Session, "after_commit")
def publish_pending_events(db: Session):
    """Publish queued events only after a successful commit."""
    events = db.info.pop("pending_events", [])

    for domain_event in events:
        publisher.publish(domain_event)


@event.listens_for(Session, "after_rollback")
def discard_pending_events(db: Session):
    """Discard events when the transaction rolls back."""
    db.info.pop("pending_events", [])