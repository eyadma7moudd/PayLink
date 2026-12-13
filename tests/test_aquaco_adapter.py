from decimal import Decimal
from uuid import uuid4

import pytest

from src.billers.contracts import BillerServiceView, InquiryRequest
from src.integrations.adapters.aquaco import AquaCoAdapter
from src.integrations.errors import BillerProtocolError, BillerUnavailableError
from src.payments.ports import BillerPayRequest, BillerStatus


class FakeTransport:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def post_xml(self, url, *, body, headers, timeout):
        self.calls.append((url, body, headers, timeout))
        if self.error:
            raise self.error
        return self.response


def make_adapter(transport):
    return AquaCoAdapter("https://aqua.example/", transport)


def make_request():
    service = BillerServiceView(
        id=uuid4(),
        biller_id=uuid4(),
        code="WATER",
        name="Water",
        service_type="WATER",
        required_fields=("meter_number",),
        min_amount=Decimal("5.00"),
        max_amount=Decimal("10000.00"),
        is_active=True,
    )
    return InquiryRequest(uuid4(), service, {"meter_number": "123456"})


def test_inquiry_parses_soap_style_xml():
    xml = """
    <Envelope><Body><InquireBillResponse>
      <Status>SUCCESS</Status>
      <BillerReference>AQ-1</BillerReference>
      <Amount>88.50</Amount>
    </InquireBillResponse></Body></Envelope>
    """
    transport = FakeTransport(xml)

    result = make_adapter(transport).inquire(make_request())

    assert result.bill_amount == Decimal("88.50")
    assert result.biller_reference == "AQ-1"
    assert transport.calls[0][2]["SOAPAction"] == "InquireBill"


def test_payment_normalizes_refusal():
    xml = "<Envelope><Status>REFUSED</Status><Reason>Bad account</Reason></Envelope>"
    request = BillerPayRequest("PL-1", uuid4(), Decimal("20.00"), {})

    result = make_adapter(FakeTransport(xml)).pay(request)

    assert result.status is BillerStatus.REFUSED
    assert result.reason == "Bad account"


def test_query_status_normalizes_success():
    xml = "<Envelope><Status>PAID</Status><BillerReference>AQ-2</BillerReference></Envelope>"

    result = make_adapter(FakeTransport(xml)).query_status(uuid4(), "PL-2")

    assert result.status is BillerStatus.CONFIRMED
    assert result.biller_reference == "AQ-2"


def test_invalid_xml_raises_protocol_error():
    with pytest.raises(BillerProtocolError):
        make_adapter(FakeTransport("<broken")).pay(
            BillerPayRequest("PL-1", uuid4(), Decimal("20.00"), {})
        )


def test_timeout_becomes_unavailable_error():
    with pytest.raises(BillerUnavailableError):
        make_adapter(FakeTransport(error=TimeoutError())).pay(
            BillerPayRequest("PL-1", uuid4(), Decimal("20.00"), {})
        )
