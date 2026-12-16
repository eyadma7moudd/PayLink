from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class FeeRuleCreateRequest(BaseModel):
    biller_id: UUID
    strategy_type: Literal["FIXED", "PERCENTAGE", "TIERED"]
    parameters: dict = Field(default_factory=dict)


class FeeRuleUpdateRequest(BaseModel):
    strategy_type: Literal["FIXED", "PERCENTAGE", "TIERED"]
    parameters: dict = Field(default_factory=dict)


class FeeRuleResponse(BaseModel):
    id: UUID
    biller_id: UUID
    strategy_type: str
    parameters: dict
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)