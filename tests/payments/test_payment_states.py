
import pytest

from src.payments.states.base import PaymentStateName
from src.payments.states.manager import PaymentStateManager


@pytest.mark.parametrize(
    "current, target",
    [
        (PaymentStateName.INITIATED, PaymentStateName.FUNDS_HELD),
        (PaymentStateName.INITIATED, PaymentStateName.REJECTED),
        (PaymentStateName.FUNDS_HELD, PaymentStateName.SENT_TO_BILLER),
        (PaymentStateName.SENT_TO_BILLER, PaymentStateName.COMPLETED),
        (PaymentStateName.SENT_TO_BILLER, PaymentStateName.FAILED),
        (PaymentStateName.SENT_TO_BILLER, PaymentStateName.UNKNOWN),
        (PaymentStateName.UNKNOWN, PaymentStateName.COMPLETED),
        (PaymentStateName.UNKNOWN, PaymentStateName.FAILED),
        (PaymentStateName.FAILED, PaymentStateName.REFUNDED),
    ],
)
def test_valid_transitions(current, target):
    result = PaymentStateManager.transition(current, target)

    assert result == target


@pytest.mark.parametrize(
    "current, target",
    [
        (PaymentStateName.INITIATED, PaymentStateName.COMPLETED),
        (PaymentStateName.FUNDS_HELD, PaymentStateName.COMPLETED),
        (PaymentStateName.COMPLETED, PaymentStateName.REFUNDED),
        (PaymentStateName.REJECTED, PaymentStateName.FUNDS_HELD),
        (PaymentStateName.REFUNDED, PaymentStateName.INITIATED),
        (PaymentStateName.UNKNOWN, PaymentStateName.REFUNDED),
    ],
)
def test_invalid_transitions(current, target):
    with pytest.raises(ValueError):
        PaymentStateManager.transition(current, target)


def test_completed_is_final():
    assert not PaymentStateManager.can_transition(
        PaymentStateName.COMPLETED,
        PaymentStateName.FAILED,
    )


def test_rejected_is_final():
    assert not PaymentStateManager.can_transition(
        PaymentStateName.REJECTED,
        PaymentStateName.FUNDS_HELD,
    )


def test_refunded_is_final():
    assert not PaymentStateManager.can_transition(
        PaymentStateName.REFUNDED,
        PaymentStateName.INITIATED,
    )
