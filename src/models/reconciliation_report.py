import uuid
from datetime import date

from sqlalchemy import Date, ForeignKey, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class ReconciliationReport(Base):
    """The result of reconciling one settlement file."""

    __tablename__ = "reconciliation_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    settlement_file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("settlement_files.id"),
        nullable=False,
        unique=True,
    )

    run_date: Mapped[date] = mapped_column(Date, nullable=False)
