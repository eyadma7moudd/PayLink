from abc import ABC, abstractmethod


class PaymentObserver(ABC):
    """Observer interface for payment lifecycle events."""

    @abstractmethod
    def on_payment_event(self, event: object) -> None:
        raise NotImplementedError
