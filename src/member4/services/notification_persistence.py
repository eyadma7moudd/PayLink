"""Persistence boundary for payment outcome notifications."""
from sqlalchemy.orm import Session
from src.member4.models import MessageTemplate, Notification
from src.member4.services.notifications import FINAL_PAYMENT_STATES, NotificationService


def process_payment_notification(db: Session, payment: dict, service: NotificationService) -> list[Notification]:
    """Render DB templates and persist independent per-channel delivery results."""
    if payment.get("status") not in FINAL_PAYMENT_STATES:
        return []
    created: list[Notification] = []
    recipients = payment.get("recipients", {})
    for channel in ("sms", "email", "push"):
        # Idempotent on redelivery: one durable outcome per payment/channel.
        existing = db.query(Notification).filter_by(payment_reference=str(payment.get("payment_reference", payment.get("reference", "N/A"))), channel=channel).first()
        if existing is not None:
            created.append(existing)
            continue
        recipient = recipients.get(channel)
        if not recipient:
            outcome = {"status": "Undelivered", "attempts": 0, "last_error": "Recipient is not configured"}
            recipient = ""
            template_code = "PAYMENT_OUTCOME_DEFAULT"
            message = f"Payment {payment.get('reference', 'N/A')} is {payment['status']}."
        else:
            template = db.query(MessageTemplate).filter_by(code="PAYMENT_OUTCOME", channel=channel, is_active=True).first()
            template_code = template.code if template else "PAYMENT_OUTCOME_DEFAULT"
            template_body = template.body if template else "Payment {reference} is {status}."
            try:
                message = template_body.format(reference=payment.get("payment_reference", payment.get("reference", "N/A")), status=payment["status"], details=payment.get("details", ""))
            except (KeyError, ValueError):
                message = f"Payment {payment.get('payment_reference', payment.get('reference', 'N/A'))} is {payment['status']}."
            channel_event = {**payment, "reference": payment.get("payment_reference", payment.get("reference", "N/A")), "message": message}
            outcome = service.deliver(channel, recipient, channel_event)
        row = Notification(payment_reference=str(payment.get("payment_reference", payment.get("reference", "N/A"))), recipient=recipient,
                           channel=channel, template_code=template_code,
                           payload={"message": message, "payment_status": payment.get("status"), "details": payment.get("details", "")},
                           status=outcome["status"], attempts=outcome["attempts"], last_error=outcome["last_error"])
        db.add(row)
        created.append(row)
    db.commit()
    for row in created:
        db.refresh(row)
    return created
