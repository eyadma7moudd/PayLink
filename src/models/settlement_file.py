import uuid
from datetime import date

from sqlalchemy import Date, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class SettlementFile(Base):
    """A settlement file received from a biller for one business date."""

    __tablename__ = "settlement_files"

    __table_args__ = (
        Index(
            "ix_settlement_files_biller_file_date",
            "biller_id",
            "file_date",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    biller_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("billers.id"), nullable=False
    )

    file_date: Mapped[date] = mapped_column(Date, nullable=False)

    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
