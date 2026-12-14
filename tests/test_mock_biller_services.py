import time

from fastapi.testclient import TestClient

from mock_billers import topupnet_service
from mock_billers.aquaco_service import app as aquaco_app
from mock_billers.electroco_service import app as electroco_app
from mock_billers.topupnet_service import app as topupnet_app


def test_electroco_v2_mock_contract():
    with TestClient(electroco_app) as client:
        assert client.get("/health").status_code == 200
        inquiry = client.post(
            "/v2/inquiries",
            json={"serviceCode": "ELECTRICITY", "meterNumber": "123456"},
        )
        payment = client.post(
            "/v2/payments",
            json={
                "paymentReference": "PL-1",
                "billerServiceId": "service-1",
                "amountPiasters": 1050,
                "inputValues": {"meter_number": "123456"},
            },
        )

    assert inquiry.json() == {
        "status": "SUCCESS",
        "billerReference": "EC-123456",
        "amountPiasters": 12345,
    }
    assert payment.json()["status"] == "PAID"


def test_electroco_mock_rejects_invalid_signature(monkeypatch):
    monkeypatch.setenv("ELECTROCO_MOCK_SIGNING_SECRET", "secret")
    with TestClient(electroco_app) as client:
        response = client.post(
            "/v2/inquiries",
            json={"serviceCode": "ELECTRICITY", "meterNumber": "123456"},
            headers={"X-API-Key": "key", "X-Signature": "invalid"},
        )

    assert response.status_code == 401


def test_electroco_mock_can_simulate_a_slow_provider(monkeypatch):
    monkeypatch.setenv("ELECTROCO_MOCK_DELAY_SECONDS", "0.05")
    with TestClient(electroco_app) as client:
        started = time.perf_counter()
        response = client.post(
            "/v2/inquiries",
            json={"serviceCode": "ELECTRICITY", "meterNumber": "123456"},
        )

    assert response.status_code == 200
    assert time.perf_counter() - started >= 0.05


def test_aquaco_mock_returns_soap_xml():
    with TestClient(aquaco_app) as client:
        response = client.post(
            "/soap/bills",
            content=(
                '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
                "<soap:Body><InquireBill><MeterNumber>123</MeterNumber>"
                "</InquireBill></soap:Body></soap:Envelope>"
            ),
            headers={"Content-Type": "text/xml"},
        )

    assert response.status_code == 200
    assert "<Status>SUCCESS</Status>" in response.text
    assert "<Amount>75.00</Amount>" in response.text


def test_topupnet_mock_returns_async_acceptance():
    with TestClient(topupnet_app) as client:
        response = client.post(
            "/v1/topups",
            json={
                "paymentReference": "PL-1",
                "serviceId": "service-1",
                "amount": "20.00",
                "inputValues": {"phone_number": "01000000000"},
                "callbackUrl": "/integrations/topupnet/callback",
            },
            headers={"Authorization": "Bearer mock-key"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "status": "ACCEPTED",
        "billerReference": "TU-PL-1",
    }


def test_topupnet_mock_dispatches_delayed_callback(monkeypatch):
    calls = []

    class FakeResponse:
        def raise_for_status(self):
            pass

    class FakeAsyncClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def post(self, url, *, json, timeout):
            calls.append((url, json, timeout))
            return FakeResponse()

    monkeypatch.setenv("TOPUPNET_MOCK_CALLBACKS_ENABLED", "true")
    monkeypatch.setenv("TOPUPNET_CALLBACK_BASE_URL", "https://paylink.example")
    monkeypatch.setenv("TOPUPNET_MOCK_CALLBACK_DELAY_SECONDS", "0")
    monkeypatch.setattr(topupnet_service.httpx, "AsyncClient", FakeAsyncClient)

    with TestClient(topupnet_app) as client:
        response = client.post(
            "/v1/topups",
            json={
                "paymentReference": "PL-ASYNC-1",
                "serviceId": "service-1",
                "amount": "20.00",
                "inputValues": {"phone_number": "01000000000"},
                "callbackUrl": "/integrations/topupnet/callback",
            },
        )

    assert response.status_code == 200
    assert calls == [
        (
            "https://paylink.example/integrations/topupnet/callback",
            {
                "callback_id": "cb-PL-ASYNC-1",
                "payment_reference": "PL-ASYNC-1",
                "status": "success",
                "biller_reference": "TU-PL-ASYNC-1",
            },
            10.0,
        )
    ]
