"""Ports for the Notifications module."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from src.models.message_template import MessageTemplate
from src.models.notification import Notification


class NotificationDeliveryError(Exception):
    """Raised when a channel provider (SMS, Email, Push) fails to deliver."""


@dataclass(frozen=True)
class UserContact:
    user_id: UUID
    phone_number: str
    email: str
    device_token: str | None = None


class ChannelSender(Protocol):
    def send(self, contact: UserContact, message: str) -> None: ...


class UserContactPort(Protocol):
    def get_contact(self, user_id: UUID) -> UserContact | None: ...


class MessageTemplateRepository(Protocol):
    def get_by_code_and_channel(
        self, code: str, channel: str
    ) -> MessageTemplate | None: ...

    def list_all(self) -> list[MessageTemplate]: ...

    def save(self, template: MessageTemplate) -> None: ...


class NotificationRepository(Protocol):
    def add(self, notification: Notification) -> None: ...

    def get(self, notification_id: UUID) -> Notification | None: ...

    def list_for_user(
        self, user_id: UUID, limit: int, offset: int
    ) -> list[Notification]: ...

    def list_pending_retries(self, max_attempts: int) -> list[Notification]: ...

    def commit(self) -> None: ...
