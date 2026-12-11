"""Observer-based payment notifications with independent channel retries."""
from dataclasses import dataclass
from typing import Protocol

FINAL_PAYMENT_STATES = {"Completed", "Failed"}
MAX_ADDITIONAL_RETRIES = 3


class NotificationSender(Protocol):
    def send(self, recipient: str, message: str) -> None: ...


@dataclass(frozen=True)
class DeliveryResult:
    status: str
    attempts: int
    last_error: str | None = None


class PaymentObserver(Protocol):
    def update(self, payment: dict) -> None: ...


class NotificationService:
    """A failed channel never changes or rolls back the payment outcome."""
    def __init__(self, senders: dict[str, NotificationSender], max_retries: int = MAX_ADDITIONAL_RETRIES):
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")
        self.senders = senders
        self.max_retries = max_retries

    def update(self, payment: dict) -> list[dict]:
        state = str(payment.get("status", ""))
        if state not in FINAL_PAYMENT_STATES:
            return []
        results = []
        # FR-22 requires SMS and push. A missing recipient/provider is recorded
        # independently; it must not prevent the other channel from being tried.
        recipients = payment.get("recipients", {})
        for channel in ("sms", "email", "push"):
            recipient = recipients.get(channel)
            if not recipient:
                results.append({"channel": channel, "recipient": "", "status": "Undelivered", "attempts": 0, "last_error": "Recipient is not configured"})
                continue
            results.append({"channel": channel, "recipient": recipient, **self.deliver(channel, recipient, payment)})
        return results

    def deliver(self, channel: str, recipient: str, payment: dict) -> dict:
        sender = self.senders.get(channel)
        if sender is None:
            return {"status": "Undelivered", "attempts": 0, "last_error": f"No sender configured for {channel}"}
        message = payment.get("message") or (f"Payment {payment.get('reference', 'N/A')} is {payment['status']}. "
                                               f"{payment.get('details', '')}").strip()
        last_error = None
        for attempt in range(1, self.max_retries + 2):
            try:
                sender.send(recipient, message)
                return {"status": "Delivered", "attempts": attempt, "last_error": None}
            except Exception as exc:  # isolate provider outages from payment processing
                last_error = str(exc)
        return {"status": "Undelivered", "attempts": self.max_retries + 1, "last_error": last_error}
