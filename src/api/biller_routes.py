"""HTTP endpoints for the biller catalog, inquiries, and callbacks."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from src.billers.catalog_service import (
    BillerCatalogService,
    BillerNotFoundError,
    BillerServiceNotFoundError,
    InactiveBillerError,
    InquiryView,
)
from src.billers.contracts import (
    BillerServiceView,
    BillerView,
    CallbackAcknowledgement,
    CallbackStatus,
    TopUpNetCallback,
)
from src.integrations.errors import BillerIntegrationError, BillerValidationError
from src.integrations.topupnet_callback_service import TopUpNetCallbackService

router = APIRouter(tags=["billers"])


class BillerResponse(BaseModel):
    id: UUID
    code: str
    name: str
    protocol: str
    base_url: str
    is_active: bool


class BillerServiceResponse(BaseModel):
    id: UUID
    biller_id: UUID
    code: str
    name: str
    service_type: str
    required_fields: tuple[str, ...]
    min_amount: Decimal
    max_amount: Decimal
    is_active: bool


class InquiryRequestBody(BaseModel):
    customer_id: UUID
    service_id: UUID
    input_values: dict[str, str] = Field(default_factory=dict)


class InquiryResponse(BaseModel):
    id: UUID
    customer_id: UUID
    biller_service_id: UUID
    bill_amount: Decimal
    fee_amount: Decimal
    total_amount: Decimal
    biller_reference: str
    expires_at: datetime


class TopUpNetCallbackBody(BaseModel):
    callback_id: str
    payment_reference: str
    status: CallbackStatus
    biller_reference: str | None = None
    reason: str | None = None


class CallbackResponse(BaseModel):
    accepted: bool
    duplicate: bool


def get_catalog_service(request: Request) -> BillerCatalogService:
    service = getattr(request.app.state, "biller_catalog_service", None)
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Biller catalog service is not configured",
        )
    return service


def get_callback_service(request: Request) -> TopUpNetCallbackService:
    service = getattr(request.app.state, "topupnet_callback_service", None)
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="TopUpNet callback service is not configured",
        )
    return service


@router.get("/billers", response_model=list[BillerResponse])
def list_billers(
    service: BillerCatalogService = Depends(get_catalog_service),  # noqa: B008
) -> list[BillerResponse]:
    return [_biller_response(biller) for biller in service.list_active_billers()]


@router.get(
    "/billers/{biller_id}/services",
    response_model=list[BillerServiceResponse],
)
def list_services(
    biller_id: UUID,
    service: BillerCatalogService = Depends(get_catalog_service),  # noqa: B008
) -> list[BillerServiceResponse]:
    return [
        _service_response(item)
        for item in service.list_active_services(biller_id)
    ]


@router.post(
    "/bill-inquiries",
    response_model=InquiryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_bill_inquiry(
    body: InquiryRequestBody,
    service: BillerCatalogService = Depends(get_catalog_service),  # noqa: B008
) -> InquiryResponse:
    try:
        inquiry = service.create_inquiry(
            customer_id=body.customer_id,
            service_id=body.service_id,
            input_values=body.input_values,
        )
    except (BillerServiceNotFoundError, BillerNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InactiveBillerError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except BillerValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except BillerIntegrationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return _inquiry_response(inquiry)


@router.post(
    "/integrations/topupnet/callback",
    response_model=CallbackResponse,
)
def receive_topupnet_callback(
    body: TopUpNetCallbackBody,
    service: TopUpNetCallbackService = Depends(get_callback_service),  # noqa: B008
) -> CallbackResponse:
    try:
        acknowledgement = service.handle(
            TopUpNetCallback(
                callback_id=body.callback_id,
                payment_reference=body.payment_reference,
                status=body.status,
                biller_reference=body.biller_reference,
                reason=body.reason,
            )
        )
    except BillerValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return _callback_response(acknowledgement)


def _biller_response(biller: BillerView) -> BillerResponse:
    return BillerResponse(
        id=biller.id,
        code=biller.code,
        name=biller.name,
        protocol=biller.protocol.value,
        base_url=biller.base_url,
        is_active=biller.is_active,
    )


def _service_response(service: BillerServiceView) -> BillerServiceResponse:
    return BillerServiceResponse(
        id=service.id,
        biller_id=service.biller_id,
        code=service.code,
        name=service.name,
        service_type=service.service_type,
        required_fields=service.required_fields,
        min_amount=service.min_amount,
        max_amount=service.max_amount,
        is_active=service.is_active,
    )


def _inquiry_response(inquiry: InquiryView) -> InquiryResponse:
    return InquiryResponse(
        id=inquiry.id,
        customer_id=inquiry.customer_id,
        biller_service_id=inquiry.biller_service_id,
        bill_amount=inquiry.bill_amount,
        fee_amount=inquiry.fee_amount,
        total_amount=inquiry.total_amount,
        biller_reference=inquiry.biller_reference,
        expires_at=inquiry.expires_at,
    )


def _callback_response(
    acknowledgement: CallbackAcknowledgement,
) -> CallbackResponse:
    return CallbackResponse(
        accepted=acknowledgement.accepted,
        duplicate=acknowledgement.duplicate,
    )
