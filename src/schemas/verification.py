from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class VerificationRequestCreate(BaseModel):
    identity_type: str = Field(min_length=1, max_length=30)
    identity_number: str = Field(min_length=1, max_length=50)


class VerificationReviewRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]


class VerificationRequestResponse(BaseModel):
    id: UUID
    user_id: UUID
    identity_type: str
    status: str
    submitted_at: datetime
    reviewed_at: datetime | None

    model_config = {"from_attributes": True}


class AccountVerificationResponse(BaseModel):
    verification_level: str
    daily_payment_limit: int