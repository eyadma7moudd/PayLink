"""Retries Unknown payments (FR-13). Start it with: python -m src.payments.worker"""

import logging
import time

from src.db.session import SessionLocal
from src.payments.dependencies import get_payment_service

logger = logging.getLogger("paylink.payments.worker")
INTERVAL_SECONDS = 30


def run_once() -> int:
    with SessionLocal() as db:
        return get_payment_service(db).process_due_retries()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            processed = run_once()
            if processed:
                logger.info("processed %s Unknown payments", processed)
        except Exception:
            logger.exception("retry run failed")
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()