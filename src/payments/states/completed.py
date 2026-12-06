
from .base import PaymentState, PaymentStateName


class CompletedState(PaymentState):
    name = PaymentStateName.COMPLETED

    def allowed_transitions(self) -> set[PaymentStateName]:
        return set()
