from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from src.api.adapter_configuration import build_biller_adapters
from src.api.dependencies import get_current_user  # JWT authentication
from src.billers.biller_repositories import SqlAlchemyCallbackLogRepository
from src.core.config import settings
from src.db.session import get_db
from src.events.contracts import serialize_event
from src.fraud.limits import FraudLimits
from src.integrations.topupnet_callback_service import TopUpNetCallbackService
from src.models.domain_event import DomainEventRecord
from src.models.user import User as CurrentUser
from src.notifications.dependencies import get_notification_service
from src.notifications.observers import NotificationPaymentObserver
from src.payments.adapters import (
    BillInquiryAdapter,
    LedgerWalletAdapter,
    LoggingEventPublisher,
    RoutingBillerGateway,
    UserAccountAdapter,
)
from src.payments.idempotency import IdempotencyService
from src.payments.refunds.service import RefundService
from src.payments.service import PaymentService
from src.payments.sql_repositories import (
    SqlIdempotencyRepository,
    SqlPaymentRepository,
    SqlRefundRepository,
)

CUSTOMER = "CUSTOMER"
AGENT = "AGENT"
SUPPORT = "SUPPORT"
ADMIN = "ADMIN"

DbSession = Annotated[Session, Depends(get_db)]


def require_roles(*roles: str):
    def checker(
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Not allowed")
        return user

    return checker


@lru_cache
def get_biller_adapters() -> dict:
    return build_biller_adapters(settings)


def get_payment_repository(db: DbSession) -> SqlPaymentRepository:
    return SqlPaymentRepository(db)


class OutboxEventPublisher:
    """Logs the event and stages a DomainEventRecord in the active DB transaction."""

    def __init__(self, db: Session):
        self._db = db
        self._fallback = LoggingEventPublisher()

    def publish(self, event: object) -> None:
        self._fallback.publish(event)
        event_type, payload = serialize_event(event)
        self._db.add(
            DomainEventRecord(
                event_type=event_type,
                payload=payload,
                status="PENDING",
            )
        )
        if event_type in ("PaymentCompleted", "PaymentFailed"):
            NotificationPaymentObserver(
                get_notification_service(self._db)
            ).on_payment_event(event)


def get_payment_service(db: DbSession) -> PaymentService:
    return PaymentService(
        repository=SqlPaymentRepository(db),
        idempotency=IdempotencyService(SqlIdempotencyRepository(db)),
        inquiries=BillInquiryAdapter(db),
        accounts=UserAccountAdapter(db),
        wallet=LedgerWalletAdapter(db),
        billers=RoutingBillerGateway(db, get_biller_adapters()),
        publisher=OutboxEventPublisher(db),
    )


def get_refund_service(db: DbSession) -> RefundService:
    return RefundService(
        payments=SqlPaymentRepository(db),
        refunds=SqlRefundRepository(db),
        wallet=LedgerWalletAdapter(db),
    )

def get_topupnet_callback_service(
    request: Request, db: DbSession
) -> TopUpNetCallbackService:
    """Callback dependency of the billers module, connected to the real PaymentService."""
    installed = getattr(request.app.state, "topupnet_callback_service", None)
    if installed is not None:
        return installed

    return TopUpNetCallbackService(
        logs=SqlAlchemyCallbackLogRepository(db),
        payments=get_payment_service(db),
        commit=db.commit,
        rollback=db.rollback,
    )


def get_limits() -> FraudLimits:
    return FraudLimits()