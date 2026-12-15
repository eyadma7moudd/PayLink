"""Adapters that connect Payment Processing to the other modules.

Each class implements one port from src/payments/ports.py on top of the code the
other members delivered, so none of their files has to change.
"""

import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.billers.biller_repositories import (
    SqlAlchemyBillerRepository,
    SqlAlchemyBillerServiceRepository,
    SqlAlchemyBillInquiryRepository,
)
from src.billers.contracts import BillerProtocol, BillerView
from src.integrations.biller_adapter_factory import DefaultBillerAdapterFactory
from src.integrations.errors import BillerIntegrationError
from src.integrations.factory import require_supported_adapter
from src.models.ledger_entry import LedgerEntry
from src.models.payment import Payment
from src.models.user import User
from src.models.wallet import Wallet
from src.payments.ports import (
    AccountInfo,
    BillerPayRequest,
    BillerResult,
    BillerTimeoutError,
    InquiryExpiredError,
    InquiryInfo,
    InquiryNotFoundError,
    InsufficientFundsError,
)
from src.services import ledger_service
from src.services.commission_service import create_agent_commission

logger = logging.getLogger("paylink.events")


class LedgerWalletAdapter:
    """WalletPort and RefundWalletPort on top of the ledger service."""

    def __init__(self, db: Session):
        self._db = db

    def _wallet_id(self, user_id: UUID) -> UUID:
        wallet_id = self._db.scalar(select(Wallet.id).where(Wallet.user_id == user_id))
        if wallet_id is None:
            raise ValueError("Wallet not found.")
        return wallet_id

    def hold_funds(self, customer_id, payment_id, amount) -> None:
        try:
            ledger_service.hold_funds(
                self._db, self._wallet_id(customer_id), payment_id, amount
            )
        except ValueError as error:
           # TODO(ledger): raise a dedicated exceptioninstead of matching the message
            if "Insufficient" in str(error):
                raise InsufficientFundsError from error
            raise

    def capture_hold(self, payment_id, fee_amount, agent_id) -> None:
        ledger_service.capture_funds(self._db, payment_id)
        if agent_id is not None:
            # the commission service reads the payment state from the database
            self._db.flush()
            create_agent_commission(self._db, payment_id)

    def release_hold(self, payment_id) -> None:
        ledger_service.release_funds(self._db, payment_id)

    def refund_completed(self, payment_id) -> None:
        """Minimal version: credits the customer back.

        TODO(ledger): reverse the fee income and the agent commission.
        """
        payment = self._db.get(Payment, payment_id)
        if payment is None:
            raise ValueError("Payment not found.")

        wallet_id = self._wallet_id(payment.customer_id)
        reference = f"REFUND-{payment.id}"

        already_refunded = self._db.scalar(
            select(LedgerEntry.id).where(
                LedgerEntry.wallet_id == wallet_id,
                LedgerEntry.reference == reference,
                LedgerEntry.entry_type == "REFUND",
            )
        )
        if already_refunded is not None:
            return  # idempotent

        ledger_service.record_entry(
            db=self._db,
            wallet_id=wallet_id,
            reference=reference,
            entry_type="REFUND",
            bucket="AVAILABLE",
            amount=payment.total_amount,
            payment_id=payment.id,
        )


class UserAccountAdapter:
    """AccountPort on top of the users table."""

    def __init__(self, db: Session):
        self._db = db

    def get_account(self, customer_id) -> AccountInfo:
        user = self._db.get(User, customer_id)
        if user is None:
            raise ValueError("User not found.")
        return AccountInfo(
            verification_level=user.verification_level or "BASIC",
            blocked_until=user.blocked_until,
        )

    def block_until(self, customer_id, until) -> None:
        user = self._db.get(User, customer_id)
        if user is not None:
            user.blocked_until = until


class BillInquiryAdapter:
    """InquiryPort on top of the bill_inquiries table."""

    def __init__(self, db: Session):
        self._inquiries = SqlAlchemyBillInquiryRepository(db)

    def get_valid_inquiry(self, inquiry_id, customer_id, now) -> InquiryInfo:
        inquiry = self._inquiries.get(inquiry_id)
        if inquiry is None or inquiry.customer_id != customer_id:
            raise InquiryNotFoundError(str(inquiry_id))
        if inquiry.expires_at <= now:
            raise InquiryExpiredError(str(inquiry_id))
        return InquiryInfo(
            id=inquiry.id,
            biller_service_id=inquiry.biller_service_id,
            bill_amount=inquiry.bill_amount,
            fee_amount=inquiry.fee_amount,
            input_values=dict(inquiry.input_values),
        )


class RoutingBillerGateway:
    """The single BillerGateway the PaymentService talks to.

    It finds the biller of the payment's service and uses the biller adapter factory to pick
    that biller's adapter. Any failure of the biller integration (unreachable,
    invalid answer, timeout) is reported as "no usable answer", so the payment
    becomes Unknown with the money held and is retried, never left half-done.
    """

    def __init__(self, db: Session, adapters: dict):
        self._services = SqlAlchemyBillerServiceRepository(db)
        self._billers = SqlAlchemyBillerRepository(db)
        self._factory = DefaultBillerAdapterFactory(adapters)

    def _adapter_for(self, biller_service_id: UUID):
        service = self._services.get(biller_service_id)
        if service is None:
            raise ValueError("Biller service not found.")
        biller = self._billers.get(service.biller_id)
        if biller is None:
            raise ValueError("Biller not found.")
        view = BillerView(
            id=biller.id,
            code=biller.code,
            name=biller.name,
            protocol=BillerProtocol(biller.protocol),
            base_url=biller.base_url,
            is_active=biller.is_active,
        )
        return require_supported_adapter(self._factory, view)

    def pay(self, request: BillerPayRequest) -> BillerResult:
        adapter = self._adapter_for(request.biller_service_id)
        try:
            return adapter.pay(request)
        except BillerIntegrationError as error:
            raise BillerTimeoutError(str(error)) from error

    def query_status(self, biller_service_id: UUID, reference: str) -> BillerResult:
        adapter = self._adapter_for(biller_service_id)
        try:
            return adapter.query_status(biller_service_id, reference)
        except BillerIntegrationError as error:
            raise BillerTimeoutError(str(error)) from error


class LoggingEventPublisher:
    """Temporary: replaced by the message broker publisher."""

    def publish(self, event: object) -> None:
        logger.info("event=%s %s", type(event).__name__, event)