from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException

from src.payments.fraud.limits import FraudLimits
from src.payments.ports import PaymentRepository
from src.payments.refunds.service import RefundService
from src.payments.service import PaymentService

CUSTOMER = "CUSTOMER"
AGENT = "AGENT"
SUPPORT = "SUPPORT"
ADMIN = "ADMIN"


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    role: str


def get_current_user(
    x_user_id: Annotated[str | None, Header()] = None,
    x_user_role: Annotated[str | None, Header()] = None,
) -> CurrentUser:
    """TEMPORARY: replaced by real authentication from the accounts module (M1)."""
    if not x_user_id or not x_user_role:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        return CurrentUser(id=UUID(x_user_id), role=x_user_role.upper())
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid user id") from None


def require_roles(*roles: str):
    def checker(
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Not allowed")
        return user

    return checker


def get_payment_service() -> PaymentService:
    raise HTTPException(status_code=503, detail="Payment service is not configured yet")


def get_refund_service() -> RefundService:
    raise HTTPException(status_code=503, detail="Refund service is not configured yet")


def get_payment_repository() -> PaymentRepository:
    raise HTTPException(status_code=503, detail="Database is not configured yet")


def get_limits() -> FraudLimits:
    return FraudLimits()