"""Concrete Observer that translates payment events into customer notifications."""

import logging
from decimal import Decimal
from uuid import UUID

from src.events.contracts import EventEnvelope
from src.notifications.observers.base import PaymentObserver
from src.notifications.service import NotificationService

logger = logging.getLogger("paylink.notifications.observer")


def _extract_field(event: object, key: str):
    if isinstance(event, EventEnvelope):
        return event.payload.get(key)
    return getattr(event, key, None)


def _event_name(event: object) -> str:
    if isinstance(event, EventEnvelope):
        return event.event_type
    return type(event).__name__


class NotificationPaymentObserver(PaymentObserver):
    """Subscribes to PaymentCompleted / PaymentFailed without coupling Payment to Notifications."""

    def __init__(self, service: NotificationService) -> None:
        self._service = service

    def on_payment_event(self, event: object) -> None:
        name = _event_name(event)
        try:
            raw_customer_id = _extract_field(event, "customer_id")
            raw_payment_id = _extract_field(event, "payment_id")
            if raw_customer_id is None or raw_payment_id is None:
                return

            customer_id = (
                raw_customer_id
                if isinstance(raw_customer_id, UUID)
                else UUID(str(raw_customer_id))
            )
            payment_id = (
                raw_payment_id
                if isinstance(raw_payment_id, UUID)
                else UUID(str(raw_payment_id))
            )
            reference = str(_extract_field(event, "reference") or "")
            total_amount = Decimal(str(_extract_field(event, "total_amount") or "0.00"))

            if name == "PaymentCompleted":
                self._service.notify_payment_completed(
                    user_id=customer_id,
                    payment_id=payment_id,
                    reference=reference,
                    total_amount=total_amount,
                )
            elif name == "PaymentFailed":
                reason = str(_extract_field(event, "reason") or "Biller declined")
                self._service.notify_payment_failed(
                    user_id=customer_id,
                    payment_id=payment_id,
                    reference=reference,
                    total_amount=total_amount,
                    reason=reason,
                )
        except Exception:
            # A notification failure must never reverse or break a payment
            logger.exception("Notification observer failed for event %s", name)
