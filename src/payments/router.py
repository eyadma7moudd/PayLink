from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response

from src.models.payment import Payment
from src.payments.dependencies import (
    ADMIN,
    AGENT,
    CUSTOMER,
    SUPPORT,
    CurrentUser,
    get_current_user,
    get_limits,
    get_payment_repository,
    get_payment_service,
    get_refund_service,
    require_roles,
)
from src.payments.fraud.limits import FraudLimits
from src.payments.ports import PaymentRepository
from src.payments.refunds.service import RefundService
from src.payments.schemas import (
    CreatePaymentBody,
    DecisionBody,
    LimitsOut,
    PaymentDetailOut,
    PaymentOut,
    RefundRequestBody,
    RefundRequestOut,
    to_payment_detail,
    to_payment_out,
)
from src.payments.service import PaymentService, PayRequest

router = APIRouter(tags=["payments"])

PaymentSvc = Annotated[PaymentService, Depends(get_payment_service)]
RefundSvc = Annotated[RefundService, Depends(get_refund_service)]
PaymentRepo = Annotated[PaymentRepository, Depends(get_payment_repository)]
AnyUser = Annotated[CurrentUser, Depends(get_current_user)]
Payer = Annotated[CurrentUser, Depends(require_roles(CUSTOMER, AGENT))]
Customer = Annotated[CurrentUser, Depends(require_roles(CUSTOMER))]
Staff = Annotated[CurrentUser, Depends(require_roles(SUPPORT, ADMIN))]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]

IN_PROGRESS = {"Initiated", "FundsHeld", "SentToBiller", "Unknown"}


def _can_view(user: CurrentUser, payment: Payment) -> bool:
    return user.role in (SUPPORT, ADMIN) or user.id in (
        payment.customer_id,
        payment.agent_id,
    )


@router.post("/payments", response_model=PaymentOut, status_code=201)
def create_payment(
    body: CreatePaymentBody,
    response: Response,
    user: Payer,
    service: PaymentSvc,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """Pay a bill. Send an `Idempotency-Key` header: repeating it returns the first result."""
    if user.role == AGENT:
        if body.customer_id is None:
            raise HTTPException(
                status_code=422, detail="customer_id is required when an agent pays"
            )
        customer_id, agent_id = body.customer_id, user.id
    else:
        customer_id, agent_id = user.id, None

    payment = service.pay(
        PayRequest(
            customer_id=customer_id,
            inquiry_id=body.inquiry_id,
            idempotency_key=idempotency_key,
            agent_id=agent_id,
        )
    )

    if payment.state in IN_PROGRESS:
        response.status_code = 202  # accepted, still processing

    return to_payment_out(payment)


@router.get("/payments", response_model=list[PaymentOut])
def my_payments(
    user: Customer, repo: PaymentRepo, limit: Limit = 20, offset: Offset = 0
):
    return [to_payment_out(p) for p in repo.list_for_customer(user.id, limit, offset)]


@router.get("/payments/limits", response_model=LimitsOut)
def view_limits(limits: Annotated[FraudLimits, Depends(get_limits)]):
    return LimitsOut.model_validate(limits)


@router.get("/payments/{reference}", response_model=PaymentDetailOut)
def get_payment(reference: str, user: AnyUser, repo: PaymentRepo):
    """Payment details with its full state history (support search, FR-20)."""
    payment = repo.get_by_reference(reference)
    if payment is None or not _can_view(user, payment):
        raise HTTPException(status_code=404, detail="Payment not found")
    return to_payment_detail(payment, repo.get_history(payment.id))


@router.post(
    "/payments/{payment_id}/refund-requests",
    response_model=RefundRequestOut,
    status_code=201,
)
def request_refund(
    payment_id: UUID, body: RefundRequestBody, user: Customer, service: RefundSvc
):
    request = service.request_refund(user.id, payment_id, body.reason)
    return RefundRequestOut.model_validate(request)


@router.get("/refund-requests", response_model=list[RefundRequestOut])
def pending_refund_requests(
    user: Staff, service: RefundSvc, limit: Limit = 20, offset: Offset = 0
):
    return [
        RefundRequestOut.model_validate(r) for r in service.list_pending(limit, offset)
    ]


@router.post(
    "/refund-requests/{request_id}/decision", response_model=RefundRequestOut
)
def decide_refund_request(
    request_id: UUID, body: DecisionBody, user: Staff, service: RefundSvc
):
    request = service.decide(request_id, user.id, body.approve)
    return RefundRequestOut.model_validate(request)
