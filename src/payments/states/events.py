from enum import Enum

from .base import PaymentStateName


class PaymentEvent(str, Enum):
    FRAUD_PASSED = "FRAUD_PASSED"
    FRAUD_FAILED = "FRAUD_FAILED"
    INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"
    REQUEST_SENT = "REQUEST_SENT"
    BILLER_CONFIRMED = "BILLER_CONFIRMED"
    BILLER_REFUSED = "BILLER_REFUSED"
    BILLER_TIMEOUT = "BILLER_TIMEOUT"
    HOLD_RELEASED = "HOLD_RELEASED"


EVENT_TARGETS: dict[PaymentEvent, PaymentStateName] = {
    PaymentEvent.FRAUD_PASSED: PaymentStateName.FUNDS_HELD,
    PaymentEvent.FRAUD_FAILED: PaymentStateName.REJECTED,
    PaymentEvent.INSUFFICIENT_FUNDS: PaymentStateName.REJECTED,
    PaymentEvent.REQUEST_SENT: PaymentStateName.SENT_TO_BILLER,
    PaymentEvent.BILLER_CONFIRMED: PaymentStateName.COMPLETED,
    PaymentEvent.BILLER_REFUSED: PaymentStateName.FAILED,
    PaymentEvent.BILLER_TIMEOUT: PaymentStateName.UNKNOWN,
    PaymentEvent.HOLD_RELEASED: PaymentStateName.REFUNDED,
}