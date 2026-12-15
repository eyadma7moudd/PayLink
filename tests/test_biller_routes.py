from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from src.api.dependencies import require_admin
from src.billers.catalog_service import BillerCatalogService
from src.billers.contracts import BillerProtocol, InquiryResult
from src.main import app
from src.models.biller import Biller
from src.models.biller_service import BillerService
from src.models.user import User


class BillerRepositoryFake:
    def __init__(self, biller):
        self.biller = biller

    def get(self, biller_id):
        return self.biller if biller_id == self.biller.id else None

    def list_active(self):
        return [self.biller] if self.biller.is_active else []

    def add(self, biller):
        self.biller = biller

    def save(self, biller):
        self.biller = biller


class ServiceRepositoryFake:
    def __init__(self, service):
        self.service = service

    def get(self, service_id):
        return self.service if service_id == self.service.id else None

    def list_active(self, biller_id=None):
        if not self.service.is_active:
            return []
        if biller_id is not None and biller_id != self.service.biller_id:
            return []
        return [self.service]

    def add(self, service):
        self.service = service

    def save(self, service):
        self.service = service


class InquiryRepositoryFake:
    def __init__(self):
        self.items = []

    def add(self, inquiry):
        self.items.append(inquiry)


class AdapterFake:
    def inquire(self, request):
        return InquiryResult(
            biller_reference="EC-API-1",
            bill_amount=Decimal("100.00"),
            input_values=dict(request.input_values),
        )


class AdapterResolverFake:
    def get_adapter(self, biller):
        return AdapterFake()


class CallbackServiceFake:
    def __init__(self, accepted=True, duplicate=False):
        self.accepted = accepted
        self.duplicate = duplicate

    def handle(self, callback):
        from src.billers.contracts import CallbackAcknowledgement

        return CallbackAcknowledgement(self.accepted, self.duplicate)


def configured_client(commit_calls=None):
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
        name="Electricity",
        service_type="ELECTRICITY",
        required_fields=["meter_number"],
        min_amount=Decimal("5.00"),
        max_amount=Decimal("10000.00"),
        is_active=True,
    )
    catalog = BillerCatalogService(
        billers=BillerRepositoryFake(biller),
        services=ServiceRepositoryFake(service),
        inquiries=InquiryRepositoryFake(),
        adapter_resolver=AdapterResolverFake(),
        fee_calculator=lambda *_: Decimal("2.00"),
        inquiry_ttl=timedelta(minutes=10),
        commit=(lambda: commit_calls.append("commit")) if commit_calls is not None else None,
        rollback=(lambda: commit_calls.append("rollback")) if commit_calls is not None else None,
    )
    app.state.biller_catalog_service = catalog
    app.state.topupnet_callback_service = CallbackServiceFake()
    return TestClient(app), biller, service


def test_list_billers_route_returns_active_catalog():
    client, biller, _ = configured_client()

    response = client.get("/billers")

    assert response.status_code == 200
    assert response.json()[0]["id"] == str(biller.id)
    assert response.json()[0]["code"] == "ELECTROCO"


def test_list_services_route_returns_required_fields_and_limits():
    client, biller, service = configured_client()

    response = client.get(f"/billers/{biller.id}/services")

    assert response.status_code == 200
    assert response.json()[0]["id"] == str(service.id)
    assert response.json()[0]["required_fields"] == ["meter_number"]
    assert response.json()[0]["min_amount"] == "5.00"


def test_bill_inquiry_route_returns_amount_fee_and_total():
    client, _, service = configured_client()

    response = client.post(
        "/bill-inquiries",
        json={
            "customer_id": str(uuid4()),
            "service_id": str(service.id),
            "input_values": {"meter_number": "123456"},
        },
    )

    assert response.status_code == 201
    assert response.json()["bill_amount"] == "100.00"
    assert response.json()["fee_amount"] == "2.00"
    assert response.json()["total_amount"] == "102.00"


def test_bill_inquiry_route_returns_validation_error_for_missing_field():
    client, _, service = configured_client()

    response = client.post(
        "/bill-inquiries",
        json={
            "customer_id": str(uuid4()),
            "service_id": str(service.id),
            "input_values": {},
        },
    )

    assert response.status_code == 400
    assert "meter_number" in response.json()["detail"]


def test_topupnet_callback_route_returns_acknowledgement():
    client, _, _ = configured_client()

    response = client.post(
        "/integrations/topupnet/callback",
        json={
            "callback_id": "cb-api-1",
            "payment_reference": "PL-1",
            "status": "success",
            "biller_reference": "TU-1",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"accepted": True, "duplicate": False}


def test_admin_can_create_biller():
    commit_calls = []
    client, _, _ = configured_client(commit_calls)
    admin = User(id=uuid4(), role="ADMIN")
    app.dependency_overrides[require_admin] = lambda: admin

    try:
        response = client.post(
            "/admin/billers",
            json={
                "code": "AQUACO",
                "name": "AquaCo",
                "protocol": "SOAP_XML",
                "base_url": "https://aqua.example",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert response.json()["code"] == "AQUACO"
    assert commit_calls == ["commit"]


def test_admin_routes_require_authentication():
    client, _, _ = configured_client()
    app.dependency_overrides.clear()

    response = client.post(
        "/admin/billers",
        json={
            "code": "AQUACO",
            "name": "AquaCo",
            "protocol": "SOAP_XML",
            "base_url": "https://aqua.example",
        },
    )

    assert response.status_code == 401
