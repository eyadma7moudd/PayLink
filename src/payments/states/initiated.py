from .base import PaymentState, PaymentStateName


class InitiatedState(PaymentState):
    name = PaymentStateName.INITIATED

    def allowed_transitions(self) -> set[PaymentStateName]:
        return {
            PaymentStateName.FUNDS_HELD,
            PaymentStateName.REJECTED,
        }
