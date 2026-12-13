
from .base import PaymentState, PaymentStateName
from .completed import CompletedState
from .failed import FailedState
from .funds_held import FundsHeldState
from .initiated import InitiatedState
from .refunded import RefundedState
from .rejected import RejectedState
from .sent_to_biller import SentToBillerState
from .unknown import UnknownState

STATE_CLASSES = {
    state.name: state
    for state in [
        InitiatedState,
        FundsHeldState,
        SentToBillerState,
        CompletedState,
        FailedState,
        UnknownState,
        RejectedState,
        RefundedState,
    ]
}


def get_state(state_name: PaymentStateName) -> PaymentState:
    state_class = STATE_CLASSES.get(state_name)

    if state_class is None:
        raise ValueError(f"Unknown payment state: {state_name}")

    return state_class()


__all__ = [
    "PaymentState",
    "PaymentStateName",
    "get_state",
]
