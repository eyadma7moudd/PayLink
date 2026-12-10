from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from src.payments.idempotency import (
    IDEMPOTENCY_TTL,
    IdempotencyConflictError,
    IdempotencyRecord,
    IdempotencyService,
    MissingIdempotencyKeyError,
    hash_request,
)

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


class FakeRepo:
    def __init__(self):
        self.items: dict[tuple, IdempotencyRecord] = {}

    def get(self, customer_id, idem_key):
        return self.items.get((customer_id, idem_key))

    def save(self, record):
        self.items[(record.customer_id, record.idem_key)] = record


@pytest.fixture
def repo():
    return FakeRepo()


@pytest.fixture
def service(repo):
    return IdempotencyService(repo)


# ---------- hash_request ----------
def test_hash_is_independent_of_key_order():
    a = {"service": "x", "amount": Decimal("350.00"), "fields": {"m": 1, "n": 2}}
    b = {"fields": {"n": 2, "m": 1}, "amount": Decimal("350.00"), "service": "x"}
    assert hash_request(a) == hash_request(b)


def test_hash_changes_when_amount_changes():
    assert hash_request({"amount": Decimal("350.00")}) != hash_request(
        {"amount": Decimal("351.00")}
    )


# ---------- check ----------
@pytest.mark.parametrize("key", [None, "", "   "])
def test_missing_key_is_rejected(service, key):
    with pytest.raises(MissingIdempotencyKeyError):
        service.check(uuid4(), key, "h1", NOW)


def test_new_key_returns_none(service):
    assert service.check(uuid4(), "key-1", "h1", NOW) is None


def test_same_key_same_request_returns_original_payment(service):
    customer, payment = uuid4(), uuid4()
    service.record(customer, "key-1", "h1", payment, NOW)

    assert service.check(customer, "key-1", "h1", NOW + timedelta(minutes=1)) == payment


def test_same_key_different_request_is_conflict(service):
    customer = uuid4()
    service.record(customer, "key-1", "h1", uuid4(), NOW)

    with pytest.raises(IdempotencyConflictError):
        service.check(customer, "key-1", "DIFFERENT", NOW)


def test_same_key_for_another_customer_is_independent(service):
    service.record(uuid4(), "key-1", "h1", uuid4(), NOW)

    assert service.check(uuid4(), "key-1", "h1", NOW) is None


def test_expired_key_is_treated_as_new(service):
    customer = uuid4()
    service.record(customer, "key-1", "h1", uuid4(), NOW)

    assert service.check(customer, "key-1", "h1", NOW + IDEMPOTENCY_TTL) is None


# ---------- record ----------
def test_record_expires_after_24_hours(service, repo):
    customer = uuid4()
    service.record(customer, "key-1", "h1", uuid4(), NOW)

    assert repo.get(customer, "key-1").expires_at == NOW + timedelta(hours=24)