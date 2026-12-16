from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    payment_id: UUID | None
    template_id: UUID
    channel: str
    status: str
    attempts: int
    created_at: datetime
    last_attempt_at: datetime | None


class MessageTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    channel: str
    body: str


class UpsertTemplateBody(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    channel: Literal["SMS", "EMAIL", "PUSH"]
    body: str = Field(min_length=1)


class RetryRunOut(BaseModel):
    processed: int
