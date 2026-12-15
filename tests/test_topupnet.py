from decimal import Decimal
from uuid import uuid4

import pytest

from src.billers.contracts import (
    BillerServiceView,
    CallbackStatus,
    InquiryRequest,
    TopUpNetCallback,
)
from src.integrations.adapters.topupnet import TopUpNetAdapter
from src.integrations.errors import BillerProtocolError
from src.integrations.topupnet_callback_service import TopUpNetCallbackService
from src.payments.ports import BillerPayRequest, BillerStatus, BillerTimeoutError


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
    return TopUpNetAdapter("https://topup.example/", "api-key", transport)


def make_request():
    service = BillerServiceView(
        id=uuid4(),
        biller_id=uuid4(),
        code="MOBILE_TOPUP",
        name="Mobile top-up",
        service_type="MOBILE_TOPUP",
        required_fields=("phone_number",),
        min_amount=Decimal("5.00"),
        max_amount=Decimal("10000.00"),
        is_active=True,
    )
    return InquiryRequest(uuid4(), service, {"phone_number": "01000000000"})


def test_inquiry_returns_amount_and_reference():
    transport = FakeTransport(
        {"status": "success", "billerReference": "TU-1", "amount": "50.00"}
    )

    result = make_adapter(transport).inquire(make_request())

    assert result.bill_amount == Decimal("50.00")
    assert result.biller_reference == "TU-1"


def test_pay_returns_accepted_for_async_response():
    transport = FakeTransport({"status": "accepted", "billerReference": "TU-2"})
    request = BillerPayRequest("PL-1", uuid4(), Decimal("20.00"), {})

    result = make_adapter(transport).pay(request)

    assert result.status is BillerStatus.ACCEPTED
    assert transport.calls[0][3]["paymentReference"] == "PL-1"


def test_pay_uses_configured_absolute_callback_url():
    provider = FakeTransport({"status": "accepted"})
    adapter = TopUpNetAdapter(
        "https://topup.example",
        "key",
        provider,
        callback_base_url="https://paylink.example",
    )

    adapter.pay(BillerPayRequest("PL-1", uuid4(), Decimal("20.00"), {}))

    assert provider.calls[0][3]["callbackUrl"] == (
        "https://paylink.example/integrations/topupnet/callback"
    )


def test_failed_topup_is_refused():
    transport = FakeTransport({"status": "failed", "reason": "Rejected"})
    request = BillerPayRequest("PL-1", uuid4(), Decimal("20.00"), {})

    result = make_adapter(transport).pay(request)

    assert result.status is BillerStatus.REFUSED
    assert result.reason == "Rejected"


def test_timeout_is_unavailable():
    with pytest.raises(BillerTimeoutError):
        make_adapter(FakeTransport(error=TimeoutError())).pay(
            BillerPayRequest("PL-1", uuid4(), Decimal("20.00"), {})
        )


def test_invalid_status_is_protocol_error():
    with pytest.raises(BillerProtocolError):
        make_adapter(FakeTransport({"status": "unknown"})).pay(
            BillerPayRequest("PL-1", uuid4(), Decimal("20.00"), {})
        )


class FakeLogRepository:
    def __init__(self):
        self.items = {}

    def find_by_provider_callback_id(self, provider, callback_id):
        return self.items.get((provider, callback_id))

    def add(self, callback):
        self.items[(callback.provider, callback.callback_id)] = callback

    def save(self, callback):
        self.items[(callback.provider, callback.callback_id)] = callback


class FakePaymentCallback:
    def __init__(self, accepted=True):
        self.accepted = accepted
        self.calls = []

    def handle_biller_result(self, reference, result):
        self.calls.append((reference, result))
        return self.accepted


def make_callback(status=CallbackStatus.SUCCESS):
    return TopUpNetCallback(
        callback_id="callback-1",
        payment_reference="PL-1",
        status=status,
        biller_reference="TU-3",
    )


def test_callback_forwards_success_and_logs_it():
    logs = FakeLogRepository()
    payments = FakePaymentCallback()

    result = TopUpNetCallbackService(logs, payments).handle(make_callback())

    assert result.accepted is True
    assert result.duplicate is False
    assert len(payments.calls) == 1
    assert payments.calls[0][1].status is BillerStatus.CONFIRMED
    assert len(logs.items) == 1


def test_hard_case_6_duplicate_callback_is_logged_without_second_transition():
    logs = FakeLogRepository()
    payments = FakePaymentCallback()
    handler = TopUpNetCallbackService(logs, payments)

    handler.handle(make_callback())
    result = handler.handle(make_callback())

    assert result.accepted is True
    assert result.duplicate is True
    assert len(payments.calls) == 1
    assert logs.items[("TOPUPNET", "callback-1")].is_duplicate is True
