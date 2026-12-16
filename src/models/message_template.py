import uuid

from sqlalchemy import String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class MessageTemplate(Base):
    __tablename__ = "message_templates"

    __table_args__ = (
        UniqueConstraint("code", "channel", name="uq_message_template_code_channel"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    channel: Mapped[str] = mapped_column(String(10), nullable=False)  # SMS | EMAIL | PUSH
    body: Mapped[str] = mapped_column(Text, nullable=False)
