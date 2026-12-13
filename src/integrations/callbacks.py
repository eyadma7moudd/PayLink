from typing import Protocol

from src.billers.contracts import (
    CallbackAcknowledgement,
    TopUpNetCallback,
)
from src.payments.ports import BillerResult


class PaymentCallbackPort(Protocol):
    def handle_biller_result(
        self,
        reference: str,
        result: BillerResult,
    ) -> bool:
        ...


class TopUpNetCallbackHandler(Protocol):
    def handle(
        self,
        callback: TopUpNetCallback,
    ) -> CallbackAcknowledgement:
        ...
