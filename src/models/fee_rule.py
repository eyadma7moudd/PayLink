import uuid

from datetime import datetime

from sqlalchemy import ForeignKey, String, DateTime, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class FeeRule(Base):

    __tablename__ = "fee_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    biller_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("billers.id"),
        unique=True,
        nullable=False
    )

    strategy_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    parameters: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )