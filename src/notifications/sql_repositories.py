from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.message_template import MessageTemplate
from src.models.notification import Notification


class SqlMessageTemplateRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_code_and_channel(
        self, code: str, channel: str
    ) -> MessageTemplate | None:
        return self._db.scalar(
            select(MessageTemplate).where(
                MessageTemplate.code == code,
                MessageTemplate.channel == channel,
            )
        )

    def list_all(self) -> list[MessageTemplate]:
        return list(self._db.scalars(select(MessageTemplate).order_by(MessageTemplate.code)))

    def save(self, template: MessageTemplate) -> None:
        self._db.add(template)
        self._db.flush()


class SqlNotificationRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, notification: Notification) -> None:
        self._db.add(notification)
        self._db.flush()

    def get(self, notification_id: UUID) -> Notification | None:
        return self._db.get(Notification, notification_id)

    def list_for_user(
        self, user_id: UUID, limit: int, offset: int
    ) -> list[Notification]:
        return list(
            self._db.scalars(
                select(Notification)
                .where(Notification.user_id == user_id)
                .order_by(Notification.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )

    def list_pending_retries(self, max_attempts: int) -> list[Notification]:
        return list(
            self._db.scalars(
                select(Notification)
                .where(
                    Notification.status == "PENDING",
                    Notification.attempts < max_attempts,
                )
                .order_by(Notification.created_at)
            )
        )

    def commit(self) -> None:
        self._db.commit()
