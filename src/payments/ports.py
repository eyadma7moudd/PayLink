from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Protocol
from uuid import UUID

from src.models.payment import Payment
from src.models.payment_state_history import PaymentStateHistory


# ---------------- errors ----------------
class InsufficientFundsError(Exception):
    """Raised by WalletPort.hold_funds when available balance < amount."""


class BillerTimeoutError(Exception):
    """Raised by BillerGateway.pay when the biller did not answer in time."""


class InquiryNotFoundError(Exception):
    pass


class InquiryExpiredError(Exception):
    pass


# ---------------- billers  ----------------
class BillerStatus(str, Enum):
    CONFIRMED = "CONFIRMED"  # biller says paid
    REFUSED = "REFUSED"  # biller says no (reason must be clear for the SMS)
    ACCEPTED = "ACCEPTED"  # async biller (TopUpNet): result comes later by callback
    TIMEOUT = "TIMEOUT"  # no answer within the timeout


@dataclass(frozen=True)
class BillerPayRequest:
    reference: str
    biller_service_id: UUID
    amount: Decimal  # bill amount in EGP (never the fee); adapter converts units
    input_values: dict  # e.g. {"meter_number": "123456"}


@dataclass(frozen=True)
class BillerResult:
    status: BillerStatus
    biller_reference: str | None = None
    reason: str | None = None


class BillerGateway(Protocol):
    """
    Contract for adapters (resolved by the Factory per service).
    - A refusal is RETURNED as BillerStatus.REFUSED with a clear `reason`, never raised.
    - No answer within the biller timeout: raise BillerTimeoutError (or return TIMEOUT).
    - Amounts are Decimal EGP; adapters convert (e.g. piasters for ElectroCo v2).
    """

    def pay(self, request: BillerPayRequest) -> BillerResult: ...

    def query_status(self, biller_service_id: UUID, reference: str) -> BillerResult: ...


@dataclass(frozen=True)
class InquiryInfo:
    id: UUID
    biller_service_id: UUID
    bill_amount: Decimal
    fee_amount: Decimal
    input_values: dict


class InquiryPort(Protocol):
    def get_valid_inquiry(
        self, inquiry_id: UUID, customer_id: UUID, now: datetime
    ) -> InquiryInfo:
        """Raise InquiryNotFoundError / InquiryExpiredError."""
        ...


# ---------------- wallet and accounts  ----------------
class WalletPort(Protocol):
    def hold_funds(self, customer_id: UUID, payment_id: UUID, amount: Decimal) -> None:
        """Available -> held. Raise InsufficientFundsError. The payment row already exists."""
        ...

    def capture_hold(
        self, payment_id: UUID, fee_amount: Decimal, agent_id: UUID | None
    ) -> None:
        """Held -> final charge, credit fee income, credit agent commission if any."""
        ...

    def release_hold(self, payment_id: UUID) -> None:
        """Held -> available."""
        ...

class RefundWalletPort(Protocol):
    def refund_completed(self, payment_id: UUID) -> None:
        """Reverse the final charge of a COMPLETED payment: credit the customer back the
        total, reverse fee income and any agent commission. Must be idempotent per payment."""
        ...

@dataclass(frozen=True)
class AccountInfo:
    verification_level: str
    blocked_until: datetime | None


class AccountPort(Protocol):
    def get_account(self, customer_id: UUID) -> AccountInfo: ...

    def block_until(self, customer_id: UUID, until: datetime) -> None: ...


# ---------------- events and persistence (payments module) ----------------
class EventPublisher(Protocol):
    def publish(self, event: object) -> None: ...


class PaymentRepository(Protocol):
    def add(self, payment: Payment) -> None:
        """Must flush so FKs (holds.payment_id) can point at the new row."""
        ...

    def add_history(self, entry: PaymentStateHistory) -> None: ...

    def get(self, payment_id: UUID) -> Payment | None: ...

    def get_by_reference(self, reference: str) -> Payment | None: ...

    def daily_total(self, customer_id: UUID, day_start: datetime) -> Decimal:
        """Sum of total_amount of Completed/FundsHeld/SentToBiller/Unknown since day_start."""
        ...

    def recent_attempts(self, customer_id: UUID, since: datetime) -> int:
        """Number of payments created by this customer since `since` (any state)."""
        ...

    def due_for_retry(self, now: datetime) -> list[Payment]:
        """Unknown payments whose next_retry_at <= now.
        Real implementation: SELECT ... FOR UPDATE SKIP LOCKED (two workers never share a row)."""
        ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...
    
    def get_history(self, payment_id: UUID) -> list[PaymentStateHistory]:
        """Ordered by changed_at."""
        ...

    def list_for_customer(
        self, customer_id: UUID, limit: int, offset: int
    ) -> list[Payment]:
        """Newest first."""
        ...
