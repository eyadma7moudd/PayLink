import uuid

from sqlalchemy import Boolean, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class ReconciliationDifference(Base):
    """A mismatch requiring investigation by support or administration."""

    __tablename__ = "reconciliation_differences"

    __table_args__ = (
        Index(
            "ix_reconciliation_differences_report_reviewed",
            "report_id",
            "reviewed",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    report_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("reconciliation_reports.id"),
        nullable=False,
    )

    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id"),
        nullable=True,
    )

    settlement_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("settlement_records.id"),
        nullable=True,
    )

    difference_type: Mapped[str] = mapped_column(
        "type",
        String(30),
        nullable=False,
    )

    note: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )

    reviewed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
