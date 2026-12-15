"""HTTP endpoints for the biller catalog, inquiries, and callbacks."""

from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.adapter_configuration import build_biller_adapters
from src.api.dependencies import require_admin
from src.billers.biller_repositories import (
    SqlAlchemyBillerRepository,
    SqlAlchemyBillerServiceRepository,
    SqlAlchemyBillInquiryRepository,
)
from src.billers.catalog_service import (
    BillerCatalogService,
    BillerNotFoundError,
    BillerServiceNotFoundError,
    DuplicateBillerError,
    DuplicateBillerServiceError,
    InactiveBillerError,
    InquiryView,
)
from src.billers.contracts import (
    BillerProtocol,
    BillerServiceView,
    BillerView,
    CallbackAcknowledgement,
    CallbackStatus,
    TopUpNetCallback,
)
from src.core.config import settings
from src.db.session import get_db
from src.integrations.biller_adapter_factory import DefaultBillerAdapterFactory
from src.integrations.errors import BillerIntegrationError, BillerValidationError
from src.integrations.topupnet_callback_service import TopUpNetCallbackService
from src.models.user import User
from src.services.fee_service import calculate_service_fee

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


class BillerManagementBody(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=100)
    protocol: BillerProtocol
    base_url: str = Field(min_length=1, max_length=255)


class BillerUpdateBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    protocol: BillerProtocol
    base_url: str = Field(min_length=1, max_length=255)


class ServiceCreateBody(BaseModel):
    biller_id: UUID
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=100)
    service_type: str = Field(min_length=1, max_length=30)
    required_fields: tuple[str, ...] = ()
    min_amount: Decimal
    max_amount: Decimal


class ServiceUpdateBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    service_type: str = Field(min_length=1, max_length=30)
    required_fields: tuple[str, ...] = ()
    min_amount: Decimal
    max_amount: Decimal


class ActiveStatusBody(BaseModel):
    is_active: bool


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


def get_catalog_service(
    request: Request,
    db: Session = Depends(get_db),
) -> BillerCatalogService:
    service = getattr(request.app.state, "biller_catalog_service", None)
    if service is not None:
        return service

    adapters = getattr(request.app.state, "biller_adapters", None)
    if adapters is None:
        adapters = build_biller_adapters(settings)
        request.app.state.biller_adapters = adapters

    return BillerCatalogService(
        billers=SqlAlchemyBillerRepository(db),
        services=SqlAlchemyBillerServiceRepository(db),
        inquiries=SqlAlchemyBillInquiryRepository(db),
        adapter_resolver=DefaultBillerAdapterFactory(adapters),
        fee_calculator=lambda biller_id, amount, calculation_date: calculate_service_fee(
            db, biller_id, amount, calculation_date
        ),
        inquiry_ttl=timedelta(minutes=settings.INQUIRY_TTL_MINUTES),
        commit=db.commit,
        rollback=db.rollback,
    )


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
    service: BillerCatalogService = Depends(get_catalog_service),
) -> list[BillerResponse]:
    return [_biller_response(biller) for biller in service.list_active_billers()]


@router.get(
    "/billers/{biller_id}/services",
    response_model=list[BillerServiceResponse],
)
def list_services(
    biller_id: UUID,
    service: BillerCatalogService = Depends(get_catalog_service),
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
    service: BillerCatalogService = Depends(get_catalog_service),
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

    service.commit()
    return _inquiry_response(inquiry)


@router.post(
    "/admin/billers",
    response_model=BillerResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_biller(
    body: BillerManagementBody,
    _admin: User = Depends(require_admin),
    service: BillerCatalogService = Depends(get_catalog_service),
) -> BillerResponse:
    try:
        biller = service.create_biller(
            code=body.code,
            name=body.name,
            protocol=body.protocol,
            base_url=body.base_url,
        )
    except BillerValidationError as exc:
        service.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DuplicateBillerError as exc:
        service.rollback()
        raise HTTPException(status_code=409, detail=f"Biller already exists: {exc}") from exc
    service.commit()
    return _biller_response(biller)


@router.patch("/admin/billers/{biller_id}", response_model=BillerResponse)
def update_biller(
    biller_id: UUID,
    body: BillerUpdateBody,
    _admin: User = Depends(require_admin),
    service: BillerCatalogService = Depends(get_catalog_service),
) -> BillerResponse:
    try:
        biller = service.update_biller(
            biller_id,
            name=body.name,
            protocol=body.protocol,
            base_url=body.base_url,
        )
    except BillerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BillerValidationError as exc:
        service.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    service.commit()
    return _biller_response(biller)


@router.patch("/admin/billers/{biller_id}/status", response_model=BillerResponse)
def set_biller_status(
    biller_id: UUID,
    body: ActiveStatusBody,
    _admin: User = Depends(require_admin),
    service: BillerCatalogService = Depends(get_catalog_service),
) -> BillerResponse:
    try:
        biller = service.set_biller_active(biller_id, body.is_active)
    except BillerNotFoundError as exc:
        service.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    service.commit()
    return _biller_response(biller)


@router.post(
    "/admin/biller-services",
    response_model=BillerServiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_biller_service(
    body: ServiceCreateBody,
    _admin: User = Depends(require_admin),
    service: BillerCatalogService = Depends(get_catalog_service),
) -> BillerServiceResponse:
    try:
        biller_service = service.create_service(
            biller_id=body.biller_id,
            code=body.code,
            name=body.name,
            service_type=body.service_type,
            required_fields=body.required_fields,
            min_amount=body.min_amount,
            max_amount=body.max_amount,
        )
    except BillerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DuplicateBillerServiceError as exc:
        service.rollback()
        raise HTTPException(
            status_code=409, detail=f"Biller service already exists: {exc}"
        ) from exc
    except BillerValidationError as exc:
        service.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    service.commit()
    return _service_response(biller_service)


@router.patch(
    "/admin/biller-services/{service_id}",
    response_model=BillerServiceResponse,
)
def update_biller_service(
    service_id: UUID,
    body: ServiceUpdateBody,
    _admin: User = Depends(require_admin),
    service: BillerCatalogService = Depends(get_catalog_service),
) -> BillerServiceResponse:
    try:
        biller_service = service.update_service(
            service_id,
            name=body.name,
            service_type=body.service_type,
            required_fields=body.required_fields,
            min_amount=body.min_amount,
            max_amount=body.max_amount,
        )
    except BillerServiceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BillerValidationError as exc:
        service.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    service.commit()
    return _service_response(biller_service)


@router.patch(
    "/admin/biller-services/{service_id}/status",
    response_model=BillerServiceResponse,
)
def set_biller_service_status(
    service_id: UUID,
    body: ActiveStatusBody,
    _admin: User = Depends(require_admin),
    service: BillerCatalogService = Depends(get_catalog_service),
) -> BillerServiceResponse:
    try:
        biller_service = service.set_service_active(service_id, body.is_active)
    except BillerServiceNotFoundError as exc:
        service.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    service.commit()
    return _service_response(biller_service)


@router.post(
    "/integrations/topupnet/callback",
    response_model=CallbackResponse,
)
def receive_topupnet_callback(
    body: TopUpNetCallbackBody,
    service: TopUpNetCallbackService = Depends(get_callback_service),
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
