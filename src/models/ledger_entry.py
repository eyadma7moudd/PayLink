import uuid

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    ForeignKey,
    String,
    DateTime,
    Numeric,
    Uuid,
    UniqueConstraint,
    func
)

from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class LedgerEntry(Base):

    __tablename__ = "ledger_entries"

    __table_args__ = (
        UniqueConstraint(
            "wallet_id",
            "reference",
            "entry_type",
            "bucket",
            name="uq_ledger_wallet_reference_type_bucket"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    wallet_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("wallets.id"),
        nullable=False
    )

    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id"),
        nullable=True
    )

    hold_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("holds.id"),
        nullable=True
    )

    top_up_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("top_ups.id"),
        nullable=True
    )

    reference: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    entry_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    bucket: Mapped[str] = mapped_column(
        String(10),
        nullable=False
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )