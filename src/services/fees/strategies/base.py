from abc import ABC, abstractmethod
from decimal import Decimal


class FeeStrategy(ABC):
    """Base interface for all fee calculation strategies."""

    def __init__(self, parameters: dict):
        self.parameters = parameters

    @abstractmethod
    def calculate(self, amount: Decimal) -> Decimal:
        """Calculate the service fee."""
        raise NotImplementedError
