
from .base import PaymentState, PaymentStateName


class FailedState(PaymentState):
    name = PaymentStateName.FAILED

    def allowed_transitions(self) -> set[PaymentStateName]:
        return {
            PaymentStateName.REFUNDED,
        }
