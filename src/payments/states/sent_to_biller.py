
from .base import PaymentState, PaymentStateName


class SentToBillerState(PaymentState):
    name = PaymentStateName.SENT_TO_BILLER

    def allowed_transitions(self) -> set[PaymentStateName]:
        return {
            PaymentStateName.COMPLETED,
            PaymentStateName.FAILED,
            PaymentStateName.UNKNOWN,
        }
