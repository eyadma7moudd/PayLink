from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from src.billers.catalog_service import (
    BillerCatalogService,
    BillerNotFoundError,
    BillerServiceNotFoundError,
    DuplicateBillerError,
    DuplicateBillerServiceError,
)
from src.billers.contracts import BillerProtocol
from src.integrations.errors import BillerValidationError
from src.models.bill_inquiry import BillInquiry
from src.models.biller import Biller
from src.models.biller_service import BillerService


class BillerRepositoryFake:
    def __init__(self, billers=None):
        self.items = {item.id: item for item in (billers or [])}

    def add(self, biller):
        self.items[biller.id] = biller

    def get(self, biller_id):
        return self.items.get(biller_id)

    def get_by_code(self, code):
        return next((item for item in self.items.values() if item.code == code), None)

    def list_active(self):
        return [item for item in self.items.values() if item.is_active]

    def save(self, biller):
        self.items[biller.id] = biller


class ServiceRepositoryFake:
    def __init__(self, services=None):
        self.items = {item.id: item for item in (services or [])}

    def add(self, service):
        self.items[service.id] = service

    def get(self, service_id):
        return self.items.get(service_id)

    def get_by_code(self, biller_id, code):
        return next(
            (
                item
                for item in self.items.values()
                if item.biller_id == biller_id and item.code == code
            ),
            None,
        )

    def list_active(self, biller_id=None):
        return [
            item
            for item in self.items.values()
            if item.is_active
            and (biller_id is None or item.biller_id == biller_id)
        ]

    def save(self, service):
        self.items[service.id] = service


class InquiryRepositoryFake:
    def add(self, inquiry: BillInquiry):
        pass


class AdapterResolverFake:
    def get_adapter(self, biller):
        raise AssertionError("The admin catalog tests must not call an adapter")


def make_catalog(billers=None, services=None):
    biller_repository = BillerRepositoryFake(billers)
    service_repository = ServiceRepositoryFake(services)
    catalog = BillerCatalogService(
        billers=biller_repository,
        services=service_repository,
        inquiries=InquiryRepositoryFake(),
        adapter_resolver=AdapterResolverFake(),
        fee_calculator=lambda *_: Decimal("0.00"),
        inquiry_ttl=timedelta(minutes=10),
    )
    return catalog, biller_repository, service_repository


def make_biller():
    return Biller(
        id=uuid4(),
        code="OLD_CODE",
        name="Old Biller",
        protocol=BillerProtocol.REST_JSON.value,
        base_url="https://old.example",
        is_active=True,
    )


def make_service(biller_id):
    return BillerService(
        id=uuid4(),
        biller_id=biller_id,
        code="WATER_BILL",
        name="Water bill",
        service_type="WATER",
        required_fields=["meter_number"],
        min_amount=Decimal("5.00"),
        max_amount=Decimal("1000.00"),
        is_active=True,
    )


def test_create_biller_normalizes_code_and_protocol():
    catalog, billers, _ = make_catalog()

    result = catalog.create_biller(
        code="electroco",
        name="ElectroCo",
        protocol="rest_json",
        base_url="https://electro.example",
    )

    assert result.code == "ELECTROCO"
    assert result.protocol is BillerProtocol.REST_JSON
    assert result.is_active is True
    assert billers.get(result.id) is not None


def test_update_biller_changes_details_but_not_identity():
    existing = make_biller()
    catalog, billers, _ = make_catalog([existing])

    result = catalog.update_biller(
        existing.id,
        name="Updated Biller",
        protocol="SOAP_XML",
        base_url="https://updated.example",
    )

    assert result.id == existing.id
    assert result.code == "OLD_CODE"
    assert result.name == "Updated Biller"
    assert result.protocol is BillerProtocol.SOAP_XML
    assert billers.get(existing.id).base_url == "https://updated.example"


def test_biller_status_can_be_toggled():
    existing = make_biller()
    catalog, _, _ = make_catalog([existing])

    disabled = catalog.set_biller_active(existing.id, False)
    enabled = catalog.set_biller_active(existing.id, True)

    assert disabled.is_active is False
    assert enabled.is_active is True


def test_unknown_biller_cannot_be_updated_or_toggled():
    catalog, _, _ = make_catalog()
    unknown_id = uuid4()

    with pytest.raises(BillerNotFoundError):
        catalog.update_biller(
            unknown_id,
            name="Biller",
            protocol="REST_JSON",
            base_url="https://example.test",
        )
    with pytest.raises(BillerNotFoundError):
        catalog.set_biller_active(unknown_id, False)


def test_create_service_requires_existing_biller_and_saves_limits():
    biller = make_biller()
    catalog, _, services = make_catalog([biller])

    result = catalog.create_service(
        biller_id=biller.id,
        code="electricity",
        name="Electricity",
        service_type="electricity",
        required_fields=("meter_number",),
        min_amount=Decimal("5.00"),
        max_amount=Decimal("10000.00"),
    )

    assert result.code == "ELECTRICITY"
    assert result.service_type == "ELECTRICITY"
    assert result.required_fields == ("meter_number",)
    assert services.get(result.id).is_active is True


def test_update_service_and_toggle_status():
    biller = make_biller()
    existing = make_service(biller.id)
    catalog, _, services = make_catalog([biller], [existing])

    updated = catalog.update_service(
        existing.id,
        name="Updated water bill",
        service_type="WATER",
        required_fields=("account_number",),
        min_amount=Decimal("10.00"),
        max_amount=Decimal("2000.00"),
    )
    disabled = catalog.set_service_active(existing.id, False)

    assert updated.name == "Updated water bill"
    assert updated.required_fields == ("account_number",)
    assert updated.min_amount == Decimal("10.00")
    assert services.get(existing.id).is_active is False
    assert disabled.is_active is False


def test_unknown_service_cannot_be_updated_or_toggled():
    catalog, _, _ = make_catalog()
    unknown_id = uuid4()

    with pytest.raises(BillerServiceNotFoundError):
        catalog.update_service(
            unknown_id,
            name="Service",
            service_type="WATER",
            required_fields=(),
            min_amount=Decimal("1.00"),
            max_amount=Decimal("2.00"),
        )
    with pytest.raises(BillerServiceNotFoundError):
        catalog.set_service_active(unknown_id, False)


@pytest.mark.parametrize(
    ("minimum", "maximum"),
    [(Decimal("-1.00"), Decimal("10.00")), (Decimal("20.00"), Decimal("10.00"))],
)
def test_invalid_service_limits_are_rejected(minimum, maximum):
    biller = make_biller()
    catalog, _, _ = make_catalog([biller])

    with pytest.raises(BillerValidationError):
        catalog.create_service(
            biller_id=biller.id,
            code="WATER",
            name="Water",
            service_type="WATER",
            required_fields=(),
            min_amount=minimum,
            max_amount=maximum,
        )


def test_empty_management_values_are_rejected():
    catalog, _, _ = make_catalog()

    with pytest.raises(BillerValidationError):
        catalog.create_biller(
            code=" ",
            name="Biller",
            protocol="REST_JSON",
            base_url="https://example.test",
        )


def test_invalid_protocol_is_rejected():
    catalog, _, _ = make_catalog()

    with pytest.raises(BillerValidationError, match="Unsupported biller protocol"):
        catalog.create_biller(
            code="NEWCO",
            name="NewCo",
            protocol="GRPC",
            base_url="https://new.example",
        )


def test_duplicate_biller_code_is_rejected():
    existing = make_biller()
    catalog, _, _ = make_catalog([existing])

    with pytest.raises(DuplicateBillerError):
        catalog.create_biller(
            code="old_code",
            name="Another Biller",
            protocol="REST_JSON",
            base_url="https://another.example",
        )


def test_duplicate_service_code_is_rejected_for_same_biller():
    biller = make_biller()
    existing = make_service(biller.id)
    catalog, _, _ = make_catalog([biller], [existing])

    with pytest.raises(DuplicateBillerServiceError):
        catalog.create_service(
            biller_id=biller.id,
            code="water_bill",
            name="Another water bill",
            service_type="WATER",
            required_fields=(),
            min_amount=Decimal("5.00"),
            max_amount=Decimal("1000.00"),
        )
