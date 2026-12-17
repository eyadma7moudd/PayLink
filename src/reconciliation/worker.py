"""Split Reconciliation worker consuming persisted payment events."""

import logging
import time

from src.db.session import SessionLocal
from src.events.bus import PostgresEventBus
from src.reconciliation.events import (
    LoggingReconciliationEventSink,
    ReconciliationEventHandler,
    ReconciliationEventSink,
)

logger = logging.getLogger("paylink.reconciliation.worker")
POLL_INTERVAL_SECONDS = 2


def run_once(sink: ReconciliationEventSink | None = None) -> int:
    """Consume pending payment outcome events once."""

    bus = PostgresEventBus(SessionLocal)
    handler = ReconciliationEventHandler(sink or LoggingReconciliationEventSink())
    bus.subscribe("PaymentCompleted", handler)
    bus.subscribe("PaymentFailed", handler)
    return bus.consume_pending()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            events_processed = run_once()
            if events_processed:
                logger.info(
                    "reconciliation worker processed %s events",
                    events_processed,
                )
        except Exception:
            logger.exception("reconciliation worker iteration failed")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
