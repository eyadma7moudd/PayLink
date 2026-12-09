
from .base import PaymentState, PaymentStateName


class FundsHeldState(PaymentState):
    name = PaymentStateName.FUNDS_HELD

    def allowed_transitions(self) -> set[PaymentStateName]:
        return {
            PaymentStateName.SENT_TO_BILLER,
        }
