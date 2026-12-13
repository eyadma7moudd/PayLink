
from .base import PaymentState, PaymentStateName


class UnknownState(PaymentState):
    name = PaymentStateName.UNKNOWN

    def allowed_transitions(self) -> set[PaymentStateName]:
        return {
            PaymentStateName.COMPLETED,
            PaymentStateName.FAILED,
        }
