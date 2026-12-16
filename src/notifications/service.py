"""Notification service with templates and retry handling (FR-22, FR-23)."""

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from src.models.message_template import MessageTemplate
from src.models.notification import Notification
from src.notifications.ports import (
    ChannelSender,
    MessageTemplateRepository,
    NotificationDeliveryError,
    NotificationRepository,
    UserContactPort,
)

# 1 initial delivery attempt + 3 retries (FR-23)
MAX_ATTEMPTS = 4

DEFAULT_TEMPLATES: dict[tuple[str, str], str] = {
    (
        "PAYMENT_COMPLETED",
        "SMS",
    ): "PayLink: Payment {reference} of {total_amount} EGP succeeded.",
    (
        "PAYMENT_COMPLETED",
        "PUSH",
    ): "Payment {reference} completed ({total_amount} EGP).",
    (
        "PAYMENT_COMPLETED",
        "EMAIL",
    ): "Your PayLink payment {reference} for {total_amount} EGP is completed.",
    (
        "PAYMENT_FAILED",
        "SMS",
    ): "PayLink: Payment {reference} failed ({reason}). Held funds released.",
    (
        "PAYMENT_FAILED",
        "PUSH",
    ): "Payment {reference} failed: {reason}. Funds released to your wallet.",
    (
        "PAYMENT_FAILED",
        "EMAIL",
    ): "Your PayLink payment {reference} failed ({reason}). Funds were released.",
}


class TemplateNotFoundError(Exception):
    pass


class NotificationService:
    def __init__(
        self,
        *,
        notifications: NotificationRepository,
        templates: MessageTemplateRepository,
        contacts: UserContactPort,
        senders: dict[str, ChannelSender],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        max_attempts: int = MAX_ATTEMPTS,
    ) -> None:
        self._notifications = notifications
        self._templates = templates
        self._contacts = contacts
        self._senders = senders
        self._clock = clock
        self._max_attempts = max_attempts

    def notify_payment_completed(
        self,
        *,
        user_id: UUID,
        payment_id: UUID,
        reference: str,
        total_amount: Decimal,
        channels: tuple[str, ...] = ("SMS", "PUSH"),
    ) -> list[Notification]:
        return self._dispatch_for_channels(
            user_id=user_id,
            payment_id=payment_id,
            template_code="PAYMENT_COMPLETED",
            channels=channels,
            context={"reference": reference, "total_amount": f"{total_amount:.2f}"},
        )

    def notify_payment_failed(
        self,
        *,
        user_id: UUID,
        payment_id: UUID,
        reference: str,
        total_amount: Decimal,
        reason: str,
        channels: tuple[str, ...] = ("SMS", "PUSH"),
    ) -> list[Notification]:
        return self._dispatch_for_channels(
            user_id=user_id,
            payment_id=payment_id,
            template_code="PAYMENT_FAILED",
            channels=channels,
            context={
                "reference": reference,
                "total_amount": f"{total_amount:.2f}",
                "reason": reason,
            },
        )

    def retry_pending(self) -> int:
        """Retry all PENDING notifications up to max_attempts, then mark UNDELIVERED."""
        pending = self._notifications.list_pending_retries(self._max_attempts)
        for notification in pending:
            template = self._find_template_by_id(notification.template_id)
            message = (
                template.body
                if template is not None
                else f"PayLink notification ({notification.channel})"
            )
            self._attempt_delivery(notification, message)
        self._notifications.commit()
        return len(pending)

    def list_for_user(
        self, user_id: UUID, limit: int = 20, offset: int = 0
    ) -> list[Notification]:
        return self._notifications.list_for_user(user_id, limit, offset)

    def list_templates(self) -> list[MessageTemplate]:
        return self._templates.list_all()

    def upsert_template(self, code: str, channel: str, body: str) -> MessageTemplate:
        normalized_channel = channel.upper()
        existing = self._templates.get_by_code_and_channel(code, normalized_channel)
        if existing is not None:
            existing.body = body
            self._templates.save(existing)
            self._notifications.commit()
            return existing

        template = MessageTemplate(
            id=uuid4(),
            code=code,
            channel=normalized_channel,
            body=body,
        )
        self._templates.save(template)
        self._notifications.commit()
        return template

    def _dispatch_for_channels(
        self,
        *,
        user_id: UUID,
        payment_id: UUID,
        template_code: str,
        channels: tuple[str, ...],
        context: dict[str, str],
    ) -> list[Notification]:
        created: list[Notification] = []
        for channel in channels:
            template = self._get_or_create_template(template_code, channel)
            message = template.body.format(**context)
            notification = Notification(
                id=uuid4(),
                user_id=user_id,
                payment_id=payment_id,
                template_id=template.id,
                channel=channel,
                status="PENDING",
                attempts=0,
                created_at=self._clock(),
            )
            self._notifications.add(notification)
            self._attempt_delivery(notification, message)
            created.append(notification)

        self._notifications.commit()
        return created

    def _attempt_delivery(self, notification: Notification, message: str) -> None:
        now = self._clock()
        notification.attempts += 1
        notification.last_attempt_at = now

        contact = self._contacts.get_contact(notification.user_id)
        sender = self._senders.get(notification.channel)

        if contact is None or sender is None:
            self._mark_failed_attempt(notification)
            return

        try:
            sender.send(contact, message)
            notification.status = "SENT"
        except (NotificationDeliveryError, OSError, RuntimeError):
            self._mark_failed_attempt(notification)

    def _mark_failed_attempt(self, notification: Notification) -> None:
        if notification.attempts >= self._max_attempts:
            notification.status = "UNDELIVERED"
        else:
            notification.status = "PENDING"

    def _get_or_create_template(self, code: str, channel: str) -> MessageTemplate:
        existing = self._templates.get_by_code_and_channel(code, channel)
        if existing is not None:
            return existing

        default_body = DEFAULT_TEMPLATES.get((code, channel))
        if default_body is None:
            raise TemplateNotFoundError(f"No template for {code}/{channel}")

        template = MessageTemplate(
            id=uuid4(),
            code=code,
            channel=channel,
            body=default_body,
        )
        self._templates.save(template)
        return template

    def _find_template_by_id(self, template_id: UUID) -> MessageTemplate | None:
        for template in self._templates.list_all():
            if template.id == template_id:
                return template
        return None
