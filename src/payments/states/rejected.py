
from .base import PaymentState, PaymentStateName


class RejectedState(PaymentState):
    name = PaymentStateName.REJECTED

    def allowed_transitions(self) -> set[PaymentStateName]:
        return set()
