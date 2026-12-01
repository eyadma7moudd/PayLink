import uuid

from sqlalchemy import ForeignKey, CHAR, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class Wallet(Base):

    __tablename__ = "wallets"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id"),
        unique=True,
        nullable=False
    )

    currency: Mapped[str] = mapped_column(
        CHAR(3),
        nullable=False
    )