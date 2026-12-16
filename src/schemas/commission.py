from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CommissionResponse(BaseModel):
    id: UUID
    payment_id: UUID
    agent_id: UUID
    amount: Decimal
    credited_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CommissionListResponse(BaseModel):
    commissions: list[CommissionResponse]
    total: int