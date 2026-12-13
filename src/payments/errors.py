from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.payments.idempotency import (
    IdempotencyConflictError,
    MissingIdempotencyKeyError,
)
from src.payments.ports import InquiryExpiredError, InquiryNotFoundError
from src.payments.refunds.service import (
    DuplicateRefundRequestError,
    RefundAlreadyDecidedError,
    RefundNotAllowedError,
    RefundRequestNotFoundError,
)
from src.payments.service import PaymentNotFoundError

EXCEPTION_STATUS: dict[type[Exception], int] = {
    MissingIdempotencyKeyError: 400,
    IdempotencyConflictError: 409,
    InquiryNotFoundError: 404,
    InquiryExpiredError: 410,
    PaymentNotFoundError: 404,
    RefundRequestNotFoundError: 404,
    RefundNotAllowedError: 409,
    DuplicateRefundRequestError: 409,
    RefundAlreadyDecidedError: 409,
}


def _make_handler(status_code: int):
    async def handler(request: Request, exc: Exception) -> JSONResponse:
        detail = str(exc) or exc.__class__.__name__
        return JSONResponse(status_code=status_code, content={"detail": detail})

    return handler


def register_exception_handlers(app: FastAPI) -> None:
    for exc_type, status_code in EXCEPTION_STATUS.items():
        app.add_exception_handler(exc_type, _make_handler(status_code))