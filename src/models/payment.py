import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base
from src.payments.states.base import PaymentStateName


class Payment(Base):
    __tablename__ = "payments"

    __table_args__ = (
        Index("ix_payments_customer_created", "customer_id", "created_at"),
        Index("ix_payments_state_next_retry", "state", "next_retry_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    reference: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=False
    )

    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    biller_service_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("biller_services.id"), nullable=False
    )

    inquiry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bill_inquiries.id"), nullable=True
    )

    bill_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    fee_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    channel: Mapped[str] = mapped_column(String(10), nullable=False)  # DIRECT | AGENT

    state: Mapped[str] = mapped_column(
        String(20), nullable=False, default=PaymentStateName.INITIATED.value
    )

    rejection_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    biller_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)

    retry_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )