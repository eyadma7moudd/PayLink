from uuid import UUID

from sqlalchemy.orm import Session

from src.models.user import User
from src.notifications.ports import UserContact


class SqlUserContactAdapter:
    """Reads customer contact info from the users table."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_contact(self, user_id: UUID) -> UserContact | None:
        user = self._db.get(User, user_id)
        if user is None:
            return None
        return UserContact(
            user_id=user.id,
            phone_number=user.phone_number,
            email=user.email,
            device_token=user.device_token,
        )
