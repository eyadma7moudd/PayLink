
from abc import ABC, abstractmethod
from enum import Enum


class PaymentStateName(str, Enum):
    INITIATED = "Initiated"
    FUNDS_HELD = "FundsHeld"
    SENT_TO_BILLER = "SentToBiller"
    COMPLETED = "Completed"
    FAILED = "Failed"
    UNKNOWN = "Unknown"
    REJECTED = "Rejected"
    REFUNDED = "Refunded"


class PaymentState(ABC):
    name: PaymentStateName

    @abstractmethod
    def allowed_transitions(self) -> set[PaymentStateName]:
        """Return the states this state can transition to."""
        raise NotImplementedError

    def can_transition_to(self, target: PaymentStateName) -> bool:
        return target in self.allowed_transitions()
