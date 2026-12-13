"""Application service for the biller catalog and inquiries.

The service depends on repository and adapter protocols rather than a concrete
database session or a specific fee implementation. This keeps the catalog
module isolated from the other members' application services.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Protocol
from uuid import UUID, uuid4

from src.billers.contracts import (
    BillerProtocol,
    BillerServiceView,
    BillerView,
    InquiryRequest,
    InquiryResult,
    validate_amount,
    validate_required_fields,
)
from src.billers.repositories import (
    BillerRepository,
    BillerServiceRepository,
    BillInquiryRepository,
)
from src.integrations.adapters.base import BillerAdapter
from src.integrations.errors import BillerValidationError
from src.models.bill_inquiry import BillInquiry
from src.models.biller import Biller
from src.models.biller_service import BillerService


class BillerNotFoundError(LookupError):
    pass


class BillerServiceNotFoundError(LookupError):
    pass


class InactiveBillerError(ValueError):
    pass


class FeeCalculator(Protocol):
    def __call__(
        self,
        biller_id: UUID,
        amount: Decimal,
        calculation_date: date,
    ) -> Decimal:
        ...


class BillerAdapterResolver(Protocol):
    def get_adapter(self, biller: BillerView) -> BillerAdapter:
        ...


@dataclass(frozen=True)
class InquiryView:
    id: UUID
    customer_id: UUID
    biller_service_id: UUID
    bill_amount: Decimal
    fee_amount: Decimal
    total_amount: Decimal
    biller_reference: str
    expires_at: datetime


class BillerCatalogService:
    def __init__(
        self,
        billers: BillerRepository,
        services: BillerServiceRepository,
        inquiries: BillInquiryRepository,
        adapter_resolver: BillerAdapterResolver,
        fee_calculator: FeeCalculator,
        inquiry_ttl: timedelta,
        valid_inquiry_status: str = "VALID",
    ) -> None:
        if inquiry_ttl <= timedelta(0):
            raise ValueError("inquiry_ttl must be positive")

        self._billers = billers
        self._services = services
        self._inquiries = inquiries
        self._adapter_resolver = adapter_resolver
        self._fee_calculator = fee_calculator
        self._inquiry_ttl = inquiry_ttl
        self._valid_inquiry_status = valid_inquiry_status

    def list_active_billers(self) -> list[BillerView]:
        return [self._to_biller_view(biller) for biller in self._billers.list_active()]

    def list_active_services(self, biller_id: UUID | None = None) -> list[BillerServiceView]:
        return [
            self._to_service_view(service)
            for service in self._services.list_active(biller_id)
        ]

    def create_biller(
        self,
        *,
        code: str,
        name: str,
        protocol: str,
        base_url: str,
    ) -> BillerView:
        self._validate_text(code, "code")
        self._validate_text(name, "name")
        self._validate_text(protocol, "protocol")
        self._validate_text(base_url, "base_url")

        biller = Biller(
            id=uuid4(),
            code=code.strip().upper(),
            name=name.strip(),
            protocol=protocol.strip().upper(),
            base_url=base_url.strip(),
            is_active=True,
        )
        self._billers.add(biller)
        return self._to_biller_view(biller)

    def update_biller(
        self,
        biller_id: UUID,
        *,
        name: str,
        protocol: str,
        base_url: str,
    ) -> BillerView:
        biller = self._billers.get(biller_id)
        if biller is None:
            raise BillerNotFoundError(str(biller_id))

        self._validate_text(name, "name")
        self._validate_text(protocol, "protocol")
        self._validate_text(base_url, "base_url")
        biller.name = name.strip()
        biller.protocol = protocol.strip().upper()
        biller.base_url = base_url.strip()
        self._billers.save(biller)
        return self._to_biller_view(biller)

    def set_biller_active(self, biller_id: UUID, is_active: bool) -> BillerView:
        biller = self._billers.get(biller_id)
        if biller is None:
            raise BillerNotFoundError(str(biller_id))
        biller.is_active = is_active
        self._billers.save(biller)
        return self._to_biller_view(biller)

    def create_service(
        self,
        *,
        biller_id: UUID,
        code: str,
        name: str,
        service_type: str,
        required_fields: tuple[str, ...],
        min_amount: Decimal,
        max_amount: Decimal,
    ) -> BillerServiceView:
        biller = self._billers.get(biller_id)
        if biller is None:
            raise BillerNotFoundError(str(biller_id))
        self._validate_service_values(
            code, name, service_type, required_fields, min_amount, max_amount
        )
        service = BillerService(
            id=uuid4(),
            biller_id=biller_id,
            code=code.strip().upper(),
            name=name.strip(),
            service_type=service_type.strip().upper(),
            required_fields=list(required_fields),
            min_amount=min_amount,
            max_amount=max_amount,
            is_active=True,
        )
        self._services.add(service)
        return self._to_service_view(service)

    def update_service(
        self,
        service_id: UUID,
        *,
        name: str,
        service_type: str,
        required_fields: tuple[str, ...],
        min_amount: Decimal,
        max_amount: Decimal,
    ) -> BillerServiceView:
        service = self._services.get(service_id)
        if service is None:
            raise BillerServiceNotFoundError(str(service_id))
        self._validate_service_values(
            service.code,
            name,
            service_type,
            required_fields,
            min_amount,
            max_amount,
        )
        service.name = name.strip()
        service.service_type = service_type.strip().upper()
        service.required_fields = list(required_fields)
        service.min_amount = min_amount
        service.max_amount = max_amount
        self._services.save(service)
        return self._to_service_view(service)

    def set_service_active(self, service_id: UUID, is_active: bool) -> BillerServiceView:
        service = self._services.get(service_id)
        if service is None:
            raise BillerServiceNotFoundError(str(service_id))
        service.is_active = is_active
        self._services.save(service)
        return self._to_service_view(service)

    def create_inquiry(
        self,
        customer_id: UUID,
        service_id: UUID,
        input_values: Mapping[str, str],
        *,
        now: datetime | None = None,
    ) -> InquiryView:
        service = self._services.get(service_id)
        if service is None:
            raise BillerServiceNotFoundError(str(service_id))
        if not service.is_active:
            raise InactiveBillerError(f"Biller service {service.code} is inactive")

        biller = self._billers.get(service.biller_id)
        if biller is None:
            raise BillerNotFoundError(str(service.biller_id))
        if not biller.is_active:
            raise InactiveBillerError(f"Biller {biller.code} is inactive")

        service_view = self._to_service_view(service)
        validate_required_fields(service_view.required_fields, input_values)

        current_time = now or datetime.now(UTC)
        adapter = self._adapter_resolver.get_adapter(self._to_biller_view(biller))
        result = adapter.inquire(
            InquiryRequest(
                customer_id=customer_id,
                service=service_view,
                input_values=dict(input_values),
            )
        )
        self._validate_inquiry_result(result, service_view)

        fee = self._fee_calculator(
            biller.id,
            result.bill_amount,
            current_time.date(),
        )
        if fee < Decimal(0):
            raise BillerValidationError("Fee cannot be negative")

        expires_at = current_time + self._inquiry_ttl
        inquiry = BillInquiry(
            id=uuid4(),
            biller_service_id=service.id,
            customer_id=customer_id,
            input_values=dict(result.input_values),
            bill_amount=result.bill_amount,
            fee_amount=fee,
            total_amount=result.bill_amount + fee,
            status=self._valid_inquiry_status,
            expires_at=expires_at,
            biller_reference=result.biller_reference,
        )
        self._inquiries.add(inquiry)

        return InquiryView(
            id=inquiry.id,
            customer_id=customer_id,
            biller_service_id=service.id,
            bill_amount=result.bill_amount,
            fee_amount=fee,
            total_amount=result.bill_amount + fee,
            biller_reference=result.biller_reference,
            expires_at=expires_at,
        )

    @staticmethod
    def _to_biller_view(biller: Biller) -> BillerView:
        return BillerView(
            id=biller.id,
            code=biller.code,
            name=biller.name,
            protocol=BillerProtocol(biller.protocol),
            base_url=biller.base_url,
            is_active=biller.is_active,
        )

    @staticmethod
    def _to_service_view(service: BillerService) -> BillerServiceView:
        return BillerServiceView(
            id=service.id,
            biller_id=service.biller_id,
            code=service.code,
            name=service.name,
            service_type=service.service_type,
            required_fields=tuple(service.required_fields),
            min_amount=service.min_amount,
            max_amount=service.max_amount,
            is_active=service.is_active,
        )

    @staticmethod
    def _validate_inquiry_result(
        result: InquiryResult,
        service: BillerServiceView,
    ) -> None:
        if not result.biller_reference.strip():
            raise BillerValidationError("Biller inquiry did not return a reference")
        validate_amount(result.bill_amount, service.min_amount, service.max_amount)

    @staticmethod
    def _validate_text(value: str, field_name: str) -> None:
        if not value or not value.strip():
            raise BillerValidationError(f"{field_name} is required")

    @classmethod
    def _validate_service_values(
        cls,
        code: str,
        name: str,
        service_type: str,
        required_fields: tuple[str, ...],
        minimum: Decimal,
        maximum: Decimal,
    ) -> None:
        cls._validate_text(code, "code")
        cls._validate_text(name, "name")
        cls._validate_text(service_type, "service_type")
        if any(not field.strip() for field in required_fields):
            raise BillerValidationError("required_fields cannot contain empty names")
        if minimum < Decimal(0) or maximum < minimum:
            raise BillerValidationError("Service amount limits are invalid")
