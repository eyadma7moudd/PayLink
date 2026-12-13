from decimal import Decimal
from uuid import uuid4

from src.billers.contracts import BillerServiceView, InquiryRequest
from src.integrations.adapters.aquaco import AquaCoAdapter
from src.integrations.adapters.electroco import ElectroCoAdapter
from src.integrations.adapters.topupnet import TopUpNetAdapter
from src.payments.ports import BillerPayRequest, BillerStatus
from tests.mocks.biller_providers import (
    JsonBillerProviderMock,
    XmlBillerProviderMock,
)


def make_service(code, service_type, fields):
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


def test_electroco_mock_supports_inquiry_and_payment():
    provider = JsonBillerProviderMock(
        {
            ("POST", "/v2/inquiries"): {
                "status": "success",
                "billerReference": "EC-1",
                "amountPiasters": 1250,
            },
            ("POST", "/v2/payments"): {
                "status": "paid",
                "billerReference": "EC-1",
            },
        }
    )
    adapter = ElectroCoAdapter(
        "https://electro.mock", "key", "secret", provider
    )
    inquiry = adapter.inquire(
        InquiryRequest(
            uuid4(),
            make_service("ELECTRICITY", "ELECTRICITY", ("meter_number",)),
            {"meter_number": "123"},
        )
    )
    result = adapter.pay(BillerPayRequest("PL-1", uuid4(), Decimal("12.50"), {}))

    assert inquiry.bill_amount == Decimal("12.50")
    assert result.status is BillerStatus.CONFIRMED
    assert [call[1] for call in provider.calls] == ["/v2/inquiries", "/v2/payments"]


def test_aquaco_mock_supports_xml_inquiry():
    provider = XmlBillerProviderMock(
        {
            "/soap/bills": """
                <Envelope><Status>SUCCESS</Status>
                <BillerReference>AQ-1</BillerReference>
                <Amount>30.00</Amount></Envelope>
            """
        }
    )
    adapter = AquaCoAdapter("https://aqua.mock", provider)

    result = adapter.inquire(
        InquiryRequest(
            uuid4(),
            make_service("WATER", "WATER", ("meter_number",)),
            {"meter_number": "456"},
        )
    )

    assert result.bill_amount == Decimal("30.00")
    assert provider.calls[0][0] == "/soap/bills"


def test_topupnet_mock_returns_async_acceptance():
    provider = JsonBillerProviderMock(
        {
            ("POST", "/v1/topups"): {
                "status": "accepted",
                "billerReference": "TU-1",
            }
        }
    )
    adapter = TopUpNetAdapter("https://topup.mock", "key", provider)

    result = adapter.pay(BillerPayRequest("PL-2", uuid4(), Decimal("50.00"), {}))

    assert result.status is BillerStatus.ACCEPTED
    assert provider.calls[0][1] == "/v1/topups"
