import uuid
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class SettlementRecord(Base):
    """One normalized row from a biller's settlement file."""

    __tablename__ = "settlement_records"

    __table_args__ = (
        Index(
            "ix_settlement_records_file_reference",
            "settlement_file_id",
            "biller_reference",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    settlement_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("settlement_files.id"),
        nullable=False,
    )

    biller_reference: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # SETTLED | FAILED
