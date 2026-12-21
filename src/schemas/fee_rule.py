from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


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


class PromotionCreateRequest(BaseModel):
    biller_id: UUID
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        return self


class PromotionResponse(BaseModel):
    id: UUID
    biller_id: UUID
    start_date: date
    end_date: date

    model_config = ConfigDict(from_attributes=True)