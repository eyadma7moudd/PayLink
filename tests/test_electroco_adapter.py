from decimal import Decimal
from uuid import uuid4

import pytest

from src.billers.contracts import BillerServiceView, InquiryRequest
from src.integrations.adapters.electroco import ElectroCoAdapter
from src.integrations.errors import (
    BillerProtocolError,
    BillerUnavailableError,
    BillerValidationError,
)
from src.payments.ports import BillerPayRequest, BillerStatus


class FakeTransport:
    def __init__(self, response=None, error=None):
        self.response = response or {}
        self.error = error
        self.calls = []

    def post(self, url, *, headers, json, timeout):
        self.calls.append(("POST", url, headers, json, timeout))
        if self.error:
            raise self.error
        return self.response

    def get(self, url, *, headers, params, timeout):
        self.calls.append(("GET", url, headers, params, timeout))
        if self.error:
            raise self.error
        return self.response


def make_adapter(transport):
    return ElectroCoAdapter(
        base_url="https://electro.example/",
        api_key="api-key",
        signing_secret="secret",
        transport=transport,
    )


def make_inquiry_request():
    service = BillerServiceView(
        id=uuid4(),
        biller_id=uuid4(),
        code="ELECTRICITY",
        name="Electricity",
        service_type="ELECTRICITY",
        required_fields=("meter_number",),
        min_amount=Decimal("5.00"),
        max_amount=Decimal("10000.00"),
        is_active=True,
    )
    return InquiryRequest(
        customer_id=uuid4(),
        service=service,
        input_values={"meter_number": "123456"},
    )


def test_inquiry_converts_piasters_to_egp():
    transport = FakeTransport(
        {"status": "success", "billerReference": "EC-1", "amountPiasters": 12345}
    )

    result = make_adapter(transport).inquire(make_inquiry_request())

    assert result.biller_reference == "EC-1"
    assert result.bill_amount == Decimal("123.45")
    assert transport.calls[0][1].endswith("/v2/inquiries")


def test_payment_converts_egp_to_piasters_and_normalizes_result():
    transport = FakeTransport({"status": "paid", "billerReference": "EC-2"})
    request = BillerPayRequest(
        reference="PL-1",
        biller_service_id=uuid4(),
        amount=Decimal("10.50"),
        input_values={"meter_number": "123456"},
    )

    result = make_adapter(transport).pay(request)

    assert result.status is BillerStatus.CONFIRMED
    assert transport.calls[0][3]["amountPiasters"] == 1050


def test_refused_payment_returns_refused_result():
    transport = FakeTransport({"status": "refused", "reason": "Invalid meter"})
    request = BillerPayRequest(
        reference="PL-1",
        biller_service_id=uuid4(),
        amount=Decimal("10.00"),
        input_values={},
    )

    result = make_adapter(transport).pay(request)

    assert result.status is BillerStatus.REFUSED
    assert result.reason == "Invalid meter"


def test_missing_meter_number_is_rejected():
    request = make_inquiry_request()
    request = InquiryRequest(
        customer_id=request.customer_id,
        service=request.service,
        input_values={},
    )

    with pytest.raises(BillerValidationError, match="meter_number"):
        make_adapter(FakeTransport()).inquire(request)


def test_timeout_becomes_unavailable_error():
    with pytest.raises(BillerUnavailableError):
        make_adapter(FakeTransport(error=TimeoutError())).pay(
            BillerPayRequest(
                reference="PL-1",
                biller_service_id=uuid4(),
                amount=Decimal("10.00"),
                input_values={},
            )
        )


def test_invalid_response_is_rejected():
    with pytest.raises(BillerProtocolError):
        make_adapter(FakeTransport({"status": "success"})).inquire(
            make_inquiry_request()
        )
