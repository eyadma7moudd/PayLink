from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from src.db.session import get_db
from src.notifications.adapters import SqlUserContactAdapter
from src.notifications.senders import default_channel_senders
from src.notifications.service import NotificationService
from src.notifications.sql_repositories import (
    SqlMessageTemplateRepository,
    SqlNotificationRepository,
)

DbSession = Annotated[Session, Depends(get_db)]


def get_notification_service(db: DbSession) -> NotificationService:
    return NotificationService(
        notifications=SqlNotificationRepository(db),
        templates=SqlMessageTemplateRepository(db),
        contacts=SqlUserContactAdapter(db),
        senders=default_channel_senders(),
    )
