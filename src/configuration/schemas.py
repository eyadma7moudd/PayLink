from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConfigSettingCreate(BaseModel):
    setting_value: str = Field(
        min_length=1,
        max_length=100,
    )


class ConfigSettingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    setting_key: str
    setting_value: str
    updated_by: UUID | None
    updated_at: datetime