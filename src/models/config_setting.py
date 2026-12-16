from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class ConfigSetting(Base):
    __tablename__ = "config_settings"

    setting_key: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
    )

    setting_value: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    updated_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )