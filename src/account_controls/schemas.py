from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BlockAccountBody(BaseModel):
    reason: str = Field(min_length=1, max_length=255)
    blocked_until: datetime | None = None


class UnblockAccountBody(BaseModel):
    reason: str = Field(default="Support unblock", max_length=255)


class AccountStatusOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    status: str
    blocked_until: datetime | None


class BillerFailureCountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    biller_code: str
    biller_name: str
    failed_count: int


class DailyAdminStatsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: str
    total_payments: int
    completed_payments: int
    failed_payments: int
    total_fees_earned: Decimal
    total_commissions_paid: Decimal
    failures_per_biller: list[BillerFailureCountOut]
