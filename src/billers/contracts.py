from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Mapping
from uuid import UUID


class BillerProtocol(str, Enum):
    REST_JSON = "REST_JSON"
    SOAP_XML = "SOAP_XML"


class CallbackStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"


@dataclass(frozen=True)
class BillerView:
    id: UUID
    code: str
    name: str
    protocol: BillerProtocol
    base_url: str
    is_active: bool


@dataclass(frozen=True)
class BillerServiceView:
    id: UUID
    biller_id: UUID
    code: str
    name: str
    service_type: str
    required_fields: tuple[str, ...]
    min_amount: Decimal
    max_amount: Decimal
    is_active: bool


@dataclass(frozen=True)
class InquiryRequest:
    customer_id: UUID
    service: BillerServiceView
    input_values: Mapping[str, str]


@dataclass(frozen=True)
class InquiryResult:
    biller_reference: str
    bill_amount: Decimal
    input_values: Mapping[str, str]


@dataclass(frozen=True)
class TopUpNetCallback:
    callback_id: str
    payment_reference: str
    status: CallbackStatus
    biller_reference: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class CallbackAcknowledgement:
    accepted: bool
    duplicate: bool = False


def validate_required_fields(
    required_fields: tuple[str, ...], input_values: Mapping[str, str]
) -> None:
    missing = sorted(
        field
        for field in required_fields
        if not input_values.get(field, "").strip()
    )
    if missing:
        from src.integrations.errors import BillerValidationError

        raise BillerValidationError(
            f"Missing required biller input fields: {', '.join(missing)}"
        )


def validate_amount(
    amount: Decimal,
    minimum: Decimal,
    maximum: Decimal,
) -> None:
    if amount < minimum or amount > maximum:
        from src.integrations.errors import BillerValidationError

        raise BillerValidationError(
            f"Amount must be between {minimum} and {maximum} EGP"
        )
