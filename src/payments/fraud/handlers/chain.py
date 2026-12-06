from src.payments.fraud.handlers.account_blocked import AccountBlockedHandler
from src.payments.fraud.handlers.daily_limit import DailyLimitHandler
from src.payments.fraud.handlers.payment_limits import PaymentLimitsHandler
from src.payments.fraud.handlers.velocity import VelocityHandler


def build_fraud_chain() -> AccountBlockedHandler:
    account_blocked = AccountBlockedHandler()
    payment_limits = PaymentLimitsHandler()
    daily_limit = DailyLimitHandler()
    velocity = VelocityHandler()

    account_blocked.set_next(payment_limits).set_next(daily_limit).set_next(velocity)

    return account_blocked