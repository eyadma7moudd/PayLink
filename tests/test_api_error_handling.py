from datetime import timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from src.billers.catalog_service import BillerCatalogService
from src.integrations.errors import BillerUnavailableError
from src.main import app


class FailingBillerRepository:
    def list_active(self):
        raise OperationalError("SELECT", {}, Exception("database offline"))


class EmptyServiceRepository:
    def get(self, service_id):
        return None

    def list_active(self, biller_id=None):
        return []


class EmptyInquiryRepository:
    def add(self, inquiry):
        pass


class UnavailableCallbackService:
    def handle(self, callback):
        raise BillerUnavailableError("TopUpNet is unavailable")


def make_catalog_with_biller_repository(billers):
    return BillerCatalogService(
        billers= billers,
        services=EmptyServiceRepository(),
        inquiries=EmptyInquiryRepository(),
        adapter_resolver=None,
        fee_calculator=lambda *_: Decimal("0.00"),
        inquiry_ttl=timedelta(minutes=10),
    )


def test_database_failure_returns_structured_503():
    app.state.biller_catalog_service = make_catalog_with_biller_repository(
        FailingBillerRepository()
    )
    client = TestClient(app)

    response = client.get("/billers")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Database service is temporarily unavailable",
        "type": "database_unavailable",
    }


def test_provider_failure_returns_structured_502():
    app.state.topupnet_callback_service = UnavailableCallbackService()
    client = TestClient(app)

    response = client.post(
        "/integrations/topupnet/callback",
        json={
            "callback_id": "cb-error-1",
            "payment_reference": "PL-1",
            "status": "success",
        },
    )

    assert response.status_code == 502
    assert response.json() == {
        "detail": "TopUpNet is unavailable",
        "type": "biller_integration_error",
    }
