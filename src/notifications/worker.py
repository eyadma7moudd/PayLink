"""Split Notifications service worker consuming real events from PostgresEventBus.

Start with: python -m src.notifications.worker
"""

import logging
import time

from src.db.session import SessionLocal
from src.events.bus import PostgresEventBus
from src.notifications.dependencies import get_notification_service
from src.notifications.observers import NotificationPaymentObserver

logger = logging.getLogger("paylink.notifications.worker")
POLL_INTERVAL_SECONDS = 2


def run_once() -> tuple[int, int]:
    """Consume pending payment events and retry pending notifications once."""
    bus = PostgresEventBus(SessionLocal)

    def handle_payment_event(envelope) -> None:
        with SessionLocal() as db:
            observer = NotificationPaymentObserver(get_notification_service(db))
            observer.on_payment_event(envelope)

    bus.subscribe("PaymentCompleted", handle_payment_event)
    bus.subscribe("PaymentFailed", handle_payment_event)

    events_processed = bus.consume_pending()
    with SessionLocal() as db:
        retries_processed = get_notification_service(db).retry_pending()
    return events_processed, retries_processed


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            events_count, retries_count = run_once()
            if events_count or retries_count:
                logger.info(
                    "notifications worker processed %s events and %s retries",
                    events_count,
                    retries_count,
                )
        except Exception:
            logger.exception("notifications worker iteration failed")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
