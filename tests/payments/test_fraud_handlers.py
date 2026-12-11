from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from src.payments.fraud.handlers import FraudContext, build_fraud_chain
from src.payments.fraud.limits import FraudLimits

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
chain = build_fraud_chain()


def ctx(**overrides):
    values = {
        "customer_id": uuid4(),
        "bill_amount": Decimal("100.00"),
        "total_amount": Decimal("102.50"),
        "current_time": NOW,
    }
    values.update(overrides)
    return FraudContext(**values)

def test_valid_payment_passes():
    assert chain.handle(ctx()).allowed


# ---------- single payment limits (FR-18) ----------
@pytest.mark.parametrize(
    "amount, word", [("4.99", "minimum"), ("10000.01", "maximum")]
)
def test_amount_outside_limits_is_rejected(amount, word):
    result = chain.handle(
        ctx(bill_amount=Decimal(amount), verification_level="VERIFIED")
    )

    assert not result.allowed
    assert word in result.reason


@pytest.mark.parametrize("amount", ["5.00", "10000.00"])
def test_limit_boundaries_are_allowed(amount):
    result = chain.handle(
        ctx(
            bill_amount=Decimal(amount),
            total_amount=Decimal(amount) + Decimal("2.50"),
            verification_level="VERIFIED",
        )
    )

    assert result.allowed


# ---------- daily limit (FR-18) ----------
def test_basic_daily_limit_exceeded():
    result = chain.handle(ctx(daily_total=Decimal("4900.00")))  # 5002.50 > 5000

    assert not result.allowed
    assert "Daily" in result.reason


def test_daily_limit_exactly_reached_is_allowed():
    assert chain.handle(ctx(daily_total=Decimal("4897.50"))).allowed  # == 5000.00


@pytest.mark.parametrize("level", ["VERIFIED", "Verified", "verified"])
def test_verified_level_uses_verified_limit_in_any_casing(level):
    result = chain.handle(ctx(daily_total=Decimal("20000.00"), verification_level=level))

    assert result.allowed


@pytest.mark.parametrize("level", ["BASIC", "Basic", "basic"])
def test_basic_level_uses_basic_limit_in_any_casing(level):
    result = chain.handle(ctx(daily_total=Decimal("6000.00"), verification_level=level))

    assert not result.allowed


# ---------- velocity (FR-19) ----------
def test_sixth_attempt_in_window_is_blocked_for_ten_minutes():
    result = chain.handle(ctx(recent_attempts=5))

    assert not result.allowed
    assert "Too many" in result.reason
    assert result.block_until == NOW + timedelta(minutes=10)


def test_fifth_attempt_is_still_allowed():
    assert chain.handle(ctx(recent_attempts=4)).allowed


# ---------- blocked account ----------
def test_blocked_account_is_rejected_until_block_expires():
    assert not chain.handle(ctx(blocked_until=NOW + timedelta(minutes=5))).allowed
    assert chain.handle(ctx(blocked_until=NOW - timedelta(seconds=1))).allowed


def test_blocked_check_runs_first():
    result = chain.handle(
        ctx(blocked_until=NOW + timedelta(minutes=5), bill_amount=Decimal("1.00"))
    )

    assert "blocked" in result.reason


# ---------- configurable limits (FR-24) ----------
def test_limits_come_from_the_context():
    limits = FraudLimits(max_amount=Decimal("500.00"))

    result = chain.handle(ctx(bill_amount=Decimal("600.00"), limits=limits))

    assert not result.allowed
    assert "maximum" in result.reason
