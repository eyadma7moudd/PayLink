from decimal import Decimal

import pytest

from src.billers.contracts import (
    BillerProtocol,
    CallbackStatus,
    TopUpNetCallback,
    validate_amount,
    validate_required_fields,
)
from src.integrations.errors import BillerValidationError


def test_required_fields_accept_non_empty_values():
    validate_required_fields(
        ("meter_number",),
        {"meter_number": "123456"},
    )


def test_required_fields_reject_missing_values():
    with pytest.raises(BillerValidationError, match="meter_number"):
        validate_required_fields(("meter_number",), {})


def test_amount_must_be_within_service_limits():
    validate_amount(Decimal("100.00"), Decimal("5.00"), Decimal("10000.00"))

    with pytest.raises(BillerValidationError):
        validate_amount(Decimal("4.99"), Decimal("5.00"), Decimal("10000.00"))


def test_topupnet_callback_contract_is_explicit():
    callback = TopUpNetCallback(
        callback_id="cb-1",
        payment_reference="PL-1",
        status=CallbackStatus.SUCCESS,
        biller_reference="TU-1",
    )

    assert callback.status is CallbackStatus.SUCCESS
    assert BillerProtocol.REST_JSON.value == "REST_JSON"
    assert callback.payment_reference == "PL-1"
