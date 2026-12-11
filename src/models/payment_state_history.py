import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class PaymentStateHistory(Base):
    __tablename__ = "payment_state_history"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("payments.id"), nullable=False, index=True
    )

    from_state: Mapped[str | None] = mapped_column(String(20), nullable=True)

    to_state: Mapped[str] = mapped_column(String(20), nullable=False)

    event: Mapped[str] = mapped_column(String(40), nullable=False)

    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )