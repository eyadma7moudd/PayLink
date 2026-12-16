from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ReconciliationUploadRequest(BaseModel):
    biller_id: UUID
    file_date: date
    file_name: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)


class ReconciliationDifferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    report_id: UUID
    payment_id: UUID | None
    settlement_record_id: UUID | None
    difference_type: str
    note: str | None
    reviewed: bool


class ReconciliationReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    settlement_file_id: UUID
    run_date: date


class ReconciliationReportDetailResponse(ReconciliationReportResponse):
    differences: list[ReconciliationDifferenceResponse]


class ReviewDifferenceRequest(BaseModel):
    reviewed: bool = True
