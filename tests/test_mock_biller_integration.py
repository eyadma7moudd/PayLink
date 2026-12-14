"""Adapter integration tests against the runnable mock biller applications."""

from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient

from mock_billers.aquaco_service import app as aquaco_app
from mock_billers.electroco_service import app as electroco_app
from mock_billers.topupnet_service import app as topupnet_app
from src.billers.contracts import BillerServiceView, InquiryRequest
from src.integrations.adapters.aquaco import AquaCoAdapter
from src.integrations.adapters.electroco import ElectroCoAdapter
from src.integrations.adapters.topupnet import TopUpNetAdapter
from src.payments.ports import BillerPayRequest, BillerStatus


class JsonAppTransport:
    def __init__(self, app):
        self._client = TestClient(app)

    def post(self, url, *, headers, json, timeout):
        response = self._client.post(
            url, headers=dict(headers), json=dict(json), timeout=timeout
        )
        response.raise_for_status()
        return response.json()

    def get(self, url, *, headers, params, timeout):
        response = self._client.get(
            url, headers=dict(headers), params=dict(params), timeout=timeout
        )
        response.raise_for_status()
        return response.json()


class XmlAppTransport:
    def __init__(self, app):
        self._client = TestClient(app)

    def post_xml(self, url, *, body, headers, timeout):
        response = self._client.post(
            url, headers=dict(headers), content=body, timeout=timeout
        )
        response.raise_for_status()
        return response.text


def make_service(code: str, service_type: str, fields: tuple[str, ...]):
    return BillerServiceView(
        id=uuid4(),
        biller_id=uuid4(),
        code=code,
        name=code,
        service_type=service_type,
        required_fields=fields,
        min_amount=Decimal("5.00"),
        max_amount=Decimal("10000.00"),
        is_active=True,
    )


def test_electroco_v2_adapter_uses_live_mock_routes():
    adapter = ElectroCoAdapter(
        "http://electroco.mock", "key", "secret", JsonAppTransport(electroco_app)
    )
    service = make_service("ELECTRICITY", "ELECTRICITY", ("meter_number",))

    inquiry = adapter.inquire(
        InquiryRequest(uuid4(), service, {"meter_number": "123456"})
    )
    payment = adapter.pay(
        BillerPayRequest("PL-EC-1", service.id, Decimal("10.50"), {})
    )
    status = adapter.query_status(service.id, "PL-EC-1")

    assert inquiry.bill_amount == Decimal("123.45")
    assert inquiry.biller_reference == "EC-123456"
    assert payment.status is BillerStatus.CONFIRMED
    assert status.status is BillerStatus.CONFIRMED


def test_electroco_v2_adapter_uses_configured_mock_signature(monkeypatch):
    monkeypatch.setenv("ELECTROCO_MOCK_SIGNING_SECRET", "secret")
    monkeypatch.setenv("ELECTROCO_MOCK_API_KEY", "key")
    adapter = ElectroCoAdapter(
        "http://electroco.mock", "key", "secret", JsonAppTransport(electroco_app)
    )
    service = make_service("ELECTRICITY", "ELECTRICITY", ("meter_number",))

    result = adapter.inquire(
        InquiryRequest(uuid4(), service, {"meter_number": "123456"})
    )

    assert result.biller_reference == "EC-123456"


def test_aquaco_adapter_uses_live_soap_mock_route():
    adapter = AquaCoAdapter("http://aquaco.mock", XmlAppTransport(aquaco_app))
    service = make_service("WATER", "WATER", ("meter_number",))

    result = adapter.inquire(InquiryRequest(uuid4(), service, {"meter_number": "456"}))

    assert result.bill_amount == Decimal("75.00")
    assert result.biller_reference == "AQ-456"


def test_aquaco_adapter_returns_configured_payment_refusal(monkeypatch):
    monkeypatch.setenv("AQUACO_MOCK_REFUSE_PAYMENTS", "true")
    monkeypatch.setenv("AQUACO_MOCK_REFUSAL_REASON", "Invalid meter number")
    adapter = AquaCoAdapter("http://aquaco.mock", XmlAppTransport(aquaco_app))
    request = BillerPayRequest("PL-AQUA-1", uuid4(), Decimal("20.00"), {})

    result = adapter.pay(request)

    assert result.status is BillerStatus.REFUSED
    assert result.reason == "Invalid meter number"


def test_topupnet_adapter_uses_live_async_mock_routes():
    adapter = TopUpNetAdapter(
        "http://topupnet.mock", "key", JsonAppTransport(topupnet_app)
    )
    service = make_service("MOBILE_TOPUP", "MOBILE_TOPUP", ("phone_number",))

    payment = adapter.pay(
        BillerPayRequest("PL-TU-1", service.id, Decimal("20.00"), {})
    )
    status = adapter.query_status(service.id, "PL-TU-1")

    assert payment.status is BillerStatus.ACCEPTED
    assert status.status is BillerStatus.ACCEPTED
