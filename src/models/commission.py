import uuid

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    ForeignKey,
    DateTime,
    Numeric,
    Uuid
)
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class Commission(Base):

    __tablename__ = "commissions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id"),
        unique=True,
        nullable=False
    )

    agent_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    credited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )