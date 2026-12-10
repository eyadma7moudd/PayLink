from decimal import Decimal
from uuid import uuid4

import pytest

from src.payments.lifecycle import InvalidTransitionError, apply_event, new_payment
from src.payments.states.base import PaymentStateName
from src.payments.states.events import PaymentEvent


def make_payment(**kwargs):
    return new_payment(
        reference="PL-TEST-1",
        customer_id=uuid4(),
        biller_service_id=uuid4(),
        bill_amount=Decimal("350.00"),
        fee_amount=Decimal("2.50"),
        **kwargs,
    )


# ---------- creation ----------
def test_new_payment_starts_initiated_with_total_and_history():
    payment, history = make_payment()

    assert payment.state == "Initiated"
    assert payment.total_amount == Decimal("352.50")
    assert payment.channel == "DIRECT"
    assert payment.retry_count == 0
    assert history.payment_id == payment.id
    assert history.from_state is None
    assert history.to_state == "Initiated"


def test_channel_is_agent_when_agent_is_given():
    payment, _ = make_payment(agent_id=uuid4())

    assert payment.channel == "AGENT"


# ---------- transitions ----------
def test_apply_event_changes_state_and_returns_history():
    payment, _ = make_payment()

    history = apply_event(payment, PaymentEvent.FRAUD_PASSED)

    assert payment.state == "FundsHeld"
    assert history.payment_id == payment.id
    assert (history.from_state, history.to_state, history.event) == (
        "Initiated",
        "FundsHeld",
        "FRAUD_PASSED",
    )


def test_happy_path_ends_completed():
    payment, _ = make_payment()

    for event in (
        PaymentEvent.FRAUD_PASSED,
        PaymentEvent.REQUEST_SENT,
        PaymentEvent.BILLER_CONFIRMED,
    ):
        apply_event(payment, event)

    assert payment.state == PaymentStateName.COMPLETED.value


def test_fraud_failure_rejects_payment():
    payment, _ = make_payment()

    apply_event(payment, PaymentEvent.FRAUD_FAILED)

    assert payment.state == PaymentStateName.REJECTED.value


def test_timeout_then_late_confirmation_completes():
    payment, _ = make_payment()
    for event in (
        PaymentEvent.FRAUD_PASSED,
        PaymentEvent.REQUEST_SENT,
        PaymentEvent.BILLER_TIMEOUT,
    ):
        apply_event(payment, event)
    assert payment.state == PaymentStateName.UNKNOWN.value

    apply_event(payment, PaymentEvent.BILLER_CONFIRMED)

    assert payment.state == PaymentStateName.COMPLETED.value


def test_refusal_then_hold_release_refunds():
    payment, _ = make_payment()
    for event in (
        PaymentEvent.FRAUD_PASSED,
        PaymentEvent.REQUEST_SENT,
        PaymentEvent.BILLER_REFUSED,
        PaymentEvent.HOLD_RELEASED,
    ):
        apply_event(payment, event)

    assert payment.state == PaymentStateName.REFUNDED.value


# ---------- invalid transitions ----------
def test_invalid_transition_raises_and_keeps_state():
    payment, _ = make_payment()

    with pytest.raises(InvalidTransitionError):
        apply_event(payment, PaymentEvent.BILLER_CONFIRMED)  # Initiated -> Completed

    assert payment.state == "Initiated"


def test_unknown_is_never_refunded_automatically():
    payment, _ = make_payment()
    payment.state = PaymentStateName.UNKNOWN.value

    with pytest.raises(InvalidTransitionError):
        apply_event(payment, PaymentEvent.HOLD_RELEASED)

    assert payment.state == "Unknown"


@pytest.mark.parametrize(
    "final_state",
    [
        PaymentStateName.COMPLETED,
        PaymentStateName.REJECTED,
        PaymentStateName.REFUNDED,
    ],
)
@pytest.mark.parametrize("event", list(PaymentEvent))
def test_final_states_never_change(final_state, event):
    payment, _ = make_payment()
    payment.state = final_state.value

    with pytest.raises(InvalidTransitionError):
        apply_event(payment, event)

    assert payment.state == final_state.value