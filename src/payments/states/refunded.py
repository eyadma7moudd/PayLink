
from .base import PaymentState, PaymentStateName


class RefundedState(PaymentState):
    name = PaymentStateName.REFUNDED

    def allowed_transitions(self) -> set[PaymentStateName]:
        return set()
