"""Duplicate-safe TopUpNet callback handling."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Protocol

from src.billers.contracts import (
    CallbackAcknowledgement,
    CallbackStatus,
    TopUpNetCallback,
)
from src.billers.repositories import CallbackLogRepository
from src.integrations.callbacks import PaymentCallbackPort
from src.integrations.errors import BillerValidationError
from src.models.callback_log import CallbackLog
from src.payments.ports import BillerResult, BillerStatus


class CallbackLogFactory(Protocol):
    def __call__(self, **kwargs) -> CallbackLog:
        ...


class TopUpNetCallbackService:
    def __init__(
        self,
        logs: CallbackLogRepository,
        payments: PaymentCallbackPort,
        commit: Callable[[], None] | None = None,
        rollback: Callable[[], None] | None = None,
    ) -> None:
        self._logs = logs
        self._payments = payments
        self._commit = commit or (lambda: None)
        self._rollback = rollback or (lambda: None)

    def handle(
        self,
        callback: TopUpNetCallback,
    ) -> CallbackAcknowledgement:
        if not callback.callback_id.strip():
            raise BillerValidationError("callback_id is required")
        if not callback.payment_reference.strip():
            raise BillerValidationError("payment_reference is required")

        duplicate = self._logs.find_by_provider_callback_id(
            "TOPUPNET", callback.callback_id
        )
        if duplicate is not None:
            duplicate.is_duplicate = True
            self._logs.save(duplicate)
            self._commit()
            return CallbackAcknowledgement(accepted=True, duplicate=True)

        result_status = (
            BillerStatus.CONFIRMED
            if callback.status is CallbackStatus.SUCCESS
            else BillerStatus.REFUSED
        )
        result = BillerResult(
            status=result_status,
            biller_reference=callback.biller_reference,
            reason=callback.reason,
        )
        accepted = self._payments.handle_biller_result(
            callback.payment_reference,
            result,
        )
        self._logs.add(
            CallbackLog(
                provider="TOPUPNET",
                callback_id=callback.callback_id,
                payment_reference=callback.payment_reference,
                payload={
                    "callback_id": callback.callback_id,
                    "payment_reference": callback.payment_reference,
                    "status": callback.status.value,
                    "biller_reference": callback.biller_reference,
                    "reason": callback.reason,
                },
                result="ACCEPTED" if accepted else "REJECTED",
                is_duplicate=False,
                received_at=datetime.now(UTC),
            )
        )
        self._commit()
        return CallbackAcknowledgement(accepted=accepted)
