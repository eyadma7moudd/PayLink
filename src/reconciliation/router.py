from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.dependencies import require_admin
from src.models.user import User
from src.reconciliation.contracts import SettlementValidationError
from src.reconciliation.dependencies import get_reconciliation_service
from src.reconciliation.schemas import (
    ReconciliationDifferenceResponse,
    ReconciliationReportDetailResponse,
    ReconciliationReportResponse,
    ReconciliationUploadRequest,
    ReviewDifferenceRequest,
)
from src.reconciliation.service import (
    DuplicateSettlementFileError,
    ReconciliationDifferenceNotFoundError,
    ReconciliationReportNotFoundError,
    ReconciliationService,
)

router = APIRouter(prefix="/admin/reconciliation", tags=["Admin Reconciliation"])

AdminUser = Annotated[User, Depends(require_admin)]
ReconciliationSvc = Annotated[
    ReconciliationService,
    Depends(get_reconciliation_service),
]


def _detail_response(result) -> ReconciliationReportDetailResponse:
    return ReconciliationReportDetailResponse(
        **ReconciliationReportResponse.model_validate(result.report).model_dump(),
        differences=[
            ReconciliationDifferenceResponse.model_validate(difference)
            for difference in result.differences
        ],
    )


@router.post(
    "/reports",
    response_model=ReconciliationReportDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_reconciliation_report(
    body: ReconciliationUploadRequest,
    admin: AdminUser,
    service: ReconciliationSvc,
):
    try:
        result = service.reconcile_csv(
            body.content,
            biller_id=body.biller_id,
            file_date=body.file_date,
            file_name=body.file_name,
            actor_id=admin.id,
        )
    except DuplicateSettlementFileError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SettlementValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=[issue.__dict__ for issue in exc.issues],
        ) from exc
    return _detail_response(result)


@router.get(
    "/reports/{report_id}",
    response_model=ReconciliationReportDetailResponse,
)
def get_reconciliation_report(
    report_id: UUID,
    admin: AdminUser,
    service: ReconciliationSvc,
):
    try:
        report = service.get_report(report_id)
        differences = service.list_differences(report_id)
    except ReconciliationReportNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Reconciliation report not found") from exc
    return ReconciliationReportDetailResponse(
        **ReconciliationReportResponse.model_validate(report).model_dump(),
        differences=[
            ReconciliationDifferenceResponse.model_validate(difference)
            for difference in differences
        ],
    )


@router.get(
    "/reports/{report_id}/differences",
    response_model=list[ReconciliationDifferenceResponse],
)
def list_reconciliation_differences(
    report_id: UUID,
    admin: AdminUser,
    service: ReconciliationSvc,
):
    try:
        return service.list_differences(report_id)
    except ReconciliationReportNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Reconciliation report not found") from exc


@router.patch(
    "/differences/{difference_id}",
    response_model=ReconciliationDifferenceResponse,
)
def review_reconciliation_difference(
    difference_id: UUID,
    body: ReviewDifferenceRequest,
    admin: AdminUser,
    service: ReconciliationSvc,
):
    try:
        return service.review_difference(
            difference_id,
            reviewed=body.reviewed,
            actor_id=admin.id,
        )
    except ReconciliationDifferenceNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Reconciliation difference not found",
        ) from exc
