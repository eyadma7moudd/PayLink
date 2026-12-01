import uuid

from datetime import date

from sqlalchemy import ForeignKey, Date, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class Promotion(Base):

    __tablename__ = "promotions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    biller_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("billers.id"),
        nullable=False
    )

    start_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    end_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )