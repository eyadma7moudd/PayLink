import uuid

from datetime import datetime

from sqlalchemy import (
    ForeignKey,
    String,
    Integer,
    DateTime,
    Boolean,
    Uuid
)
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class OTPCode(Base):

    __tablename__ = "otp_codes"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False
    )

    code_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False
    )