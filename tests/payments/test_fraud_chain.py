
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from src.payments.fraud.handlers.base import FraudContext
from src.payments.fraud.handlers.chain import build_fraud_chain


def make_context(**overrides):
    data = {
        "customer_id": uuid4(),
        "bill_amount": Decimal("100.00"),
        "total_amount": Decimal("102.50"),
        "daily_total": Decimal("0.00"),
        "verification_level": "Basic",
        "recent_attempts": 0,
        "blocked_until": None,
        "current_time": datetime(2026, 12, 6, 12, 0, tzinfo=UTC),
    }
    data.update(overrides)
    return FraudContext(**data)


def test_valid_payment_passes_all_handlers():
    chain = build_fraud_chain()

    result = chain.handle(make_context())

    assert result.allowed is True
    assert result.reason is None


def test_active_account_block_is_rejected():
    chain = build_fraud_chain()
    now = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)

    context = make_context(
        blocked_until=now + timedelta(minutes=5),
        current_time=now,
    )

    result = chain.handle(context)

    assert result.allowed is False
    assert result.reason == "Account is temporarily blocked"


def test_expired_account_block_does_not_reject_payment():
    chain = build_fraud_chain()
    now = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)

    context = make_context(
        blocked_until=now - timedelta(minutes=1),
        current_time=now,
    )

    result = chain.handle(context)

    assert result.allowed is True


def test_payment_below_minimum_is_rejected():
    chain = build_fraud_chain()

    result = chain.handle(
        make_context(bill_amount=Decimal("4.99"))
    )

    assert result.allowed is False
    assert result.reason == "Payment amount is below the minimum limit of 5.00 EGP"


def test_payment_at_minimum_is_allowed():
    chain = build_fraud_chain()

    result = chain.handle(
        make_context(
            bill_amount=Decimal("5.00"),
            total_amount=Decimal("7.50"),
        )
    )

    assert result.allowed is True


def test_payment_above_maximum_is_rejected():
    chain = build_fraud_chain()

    result = chain.handle(
        make_context(bill_amount=Decimal("10000.01"))
    )

    assert result.allowed is False
    assert result.reason == "Payment amount exceeds the maximum limit of 10000.00 EGP"


def test_payment_at_maximum_is_allowed():
    chain = build_fraud_chain()

    result = chain.handle(
        make_context(
            bill_amount=Decimal("10000.00"),
            total_amount=Decimal("10002.50"),
            daily_total=Decimal("0.00"),
            verification_level="Verified",
        )
    )

    assert result.allowed is True


def test_basic_user_daily_limit_is_enforced():
    chain = build_fraud_chain()

    result = chain.handle(
        make_context(
            daily_total=Decimal("4900.00"),
            total_amount=Decimal("102.50"),
        )
    )

    assert result.allowed is False
    assert result.reason == "Daily payment limit of 5000.00 EGP exceeded"



def test_basic_user_at_daily_limit_is_allowed():
    chain = build_fraud_chain()

    result = chain.handle(
        make_context(
            daily_total=Decimal("4897.50"),
            total_amount=Decimal("102.50"),
        )
    )

    assert result.allowed is True


def test_verified_user_has_higher_daily_limit():
    chain = build_fraud_chain()

    result = chain.handle(
        make_context(
            daily_total=Decimal("10000.00"),
            total_amount=Decimal("102.50"),
            verification_level="Verified",
        )
    )

    assert result.allowed is True


def test_verified_user_daily_limit_is_enforced():
    chain = build_fraud_chain()

    result = chain.handle(
        make_context(
            daily_total=Decimal("29900.00"),
            total_amount=Decimal("102.50"),
            verification_level="Verified",
        )
    )

    assert result.allowed is False
    assert result.reason == "Daily payment limit of 30000.00 EGP exceeded"


def test_first_five_attempts_do_not_trigger_velocity_block():
    chain = build_fraud_chain()

    result = chain.handle(
        make_context(recent_attempts=4)
    )

    assert result.allowed is True


def test_sixth_attempt_triggers_ten_minute_block():
    chain = build_fraud_chain()
    now = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)

    result = chain.handle(
        make_context(
            recent_attempts=5,
            current_time=now,
        )
    )

    assert result.allowed is False
    assert result.reason == (
    "Too many payment attempts. Account blocked for 10 minutes."
    )
    assert result.block_until == now + timedelta(minutes=10)


def test_blocked_account_is_rejected_before_other_checks():
    chain = build_fraud_chain()
    now = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)

    result = chain.handle(
        make_context(
            blocked_until=now + timedelta(minutes=10),
            bill_amount=Decimal("1.00"),
            current_time=now,
        )
    )

    assert result.allowed is False
    assert result.reason == "Account is temporarily blocked"
