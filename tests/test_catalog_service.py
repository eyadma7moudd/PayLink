from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from src.billers.catalog_service import (
    BillerCatalogService,
    InactiveBillerError,
)
from src.billers.contracts import (
    BillerProtocol,
    InquiryResult,
)
from src.integrations.errors import BillerValidationError, UnsupportedBillerError
from src.models.bill_inquiry import BillInquiry
from src.models.biller import Biller
from src.models.biller_service import BillerService


class FakeBillerRepository:
    def __init__(self, billers):
        self.billers = {biller.id: biller for biller in billers}

    def get(self, biller_id):
        return self.billers.get(biller_id)

    def list_active(self):
        return [biller for biller in self.billers.values() if biller.is_active]


class FakeServiceRepository:
    def __init__(self, services):
        self.services = {service.id: service for service in services}

    def get(self, service_id):
        return self.services.get(service_id)

    def list_active(self, biller_id=None):
        return [
            service
            for service in self.services.values()
            if service.is_active
            and (biller_id is None or service.biller_id == biller_id)
        ]


class FakeInquiryRepository:
    def __init__(self):
        self.items: list[BillInquiry] = []

    def add(self, inquiry):
        self.items.append(inquiry)


class FakeAdapter:
    def __init__(self, result):
        self.result = result

    def inquire(self, request):
        return self.result


class FakeAdapterResolver:
    def __init__(self, adapter):
        self.adapter = adapter

    def get_adapter(self, biller):
        return self.adapter


class MissingAdapterResolver:
    def get_adapter(self, biller):
        raise KeyError(biller.code)


def make_service():
    biller = Biller(
        id=uuid4(),
        code="ELECTROCO",
        name="ElectroCo",
        protocol=BillerProtocol.REST_JSON.value,
        base_url="https://electro.example",
        is_active=True,
    )
    service = BillerService(
        id=uuid4(),
        biller_id=biller.id,
        code="ELECTRICITY",
        name="Electricity bill",
        service_type="ELECTRICITY",
        required_fields=["meter_number"],
        min_amount=Decimal("5.00"),
        max_amount=Decimal("10000.00"),
        is_active=True,
    )
    result = InquiryResult(
        biller_reference="EC-123",
        bill_amount=Decimal("100.00"),
        input_values={"meter_number": "123456"},
    )
    inquiries = FakeInquiryRepository()
    service_layer = BillerCatalogService(
        billers=FakeBillerRepository([biller]),
        services=FakeServiceRepository([service]),
        inquiries=inquiries,
        adapter_resolver=FakeAdapterResolver(FakeAdapter(result)),
        fee_calculator=lambda biller_id, amount, calculation_date: Decimal("2.00"),
        inquiry_ttl=timedelta(minutes=10),
    )
    return service_layer, biller, service, inquiries


def test_lists_only_active_billers_and_services():
    service_layer, biller, _service, _ = make_service()

    billers = service_layer.list_active_billers()
    services = service_layer.list_active_services(biller.id)

    assert [item.code for item in billers] == ["ELECTROCO"]
    assert [item.code for item in services] == ["ELECTRICITY"]
    assert services[0].required_fields == ("meter_number",)


def test_creates_inquiry_with_fee_total_and_expiration():
    service_layer, _biller, service, inquiries = make_service()
    now = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)

    inquiry = service_layer.create_inquiry(
        customer_id=uuid4(),
        service_id=service.id,
        input_values={"meter_number": "123456"},
        now=now,
    )

    assert inquiry.bill_amount == Decimal("100.00")
    assert inquiry.fee_amount == Decimal("2.00")
    assert inquiry.total_amount == Decimal("102.00")
    assert inquiry.expires_at == now + timedelta(minutes=10)
    assert len(inquiries.items) == 1
    assert inquiries.items[0].status == "VALID"


def test_rejects_missing_required_input():
    service_layer, _, service, _ = make_service()

    with pytest.raises(BillerValidationError, match="meter_number"):
        service_layer.create_inquiry(
            customer_id=uuid4(),
            service_id=service.id,
            input_values={},
        )


def test_rejects_inactive_service():
    service_layer, _, service, _ = make_service()
    service.is_active = False

    with pytest.raises(InactiveBillerError):
        service_layer.create_inquiry(
            customer_id=uuid4(),
            service_id=service.id,
            input_values={"meter_number": "123456"},
        )


def test_unknown_adapter_is_normalized_to_supported_biller_error():
    service_layer, _biller, service, _ = make_service()
    service_layer._adapter_resolver = MissingAdapterResolver()

    with pytest.raises(UnsupportedBillerError):
        service_layer.create_inquiry(
            customer_id=uuid4(),
            service_id=service.id,
            input_values={"meter_number": "123456"},
        )
