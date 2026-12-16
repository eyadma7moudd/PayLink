"""Hard case #1: the same request arrives twice at the same moment."""

from src.payments.idempotency import (
    DuplicateIdempotencyKeyError,
    IdempotencyService,
)
from tests.payments.fakes import InMemoryIdempotencyRepo
from tests.payments.test_payment_service import Harness


class RacingIdempotencyRepo(InMemoryIdempotencyRepo):
    """Lets the second request miss the key once, as in a real race."""

    def __init__(self):
        super().__init__()
        self.miss_next_get = False

    def get(self, customer_id, idem_key):
        if self.miss_next_get:
            self.miss_next_get = False
            return None
        return super().get(customer_id, idem_key)

    def save(self, record):
        if (record.customer_id, record.idem_key) in self.items:
            raise DuplicateIdempotencyKeyError
        super().save(record)


def test_simultaneous_duplicate_returns_first_payment():
    h = Harness()
    keys = RacingIdempotencyRepo()
    h.service._idempotency = IdempotencyService(keys)
    first = h.pay(key="abc")

    committed = dict(h.repo.payments)
    h.repo.rollback = lambda: setattr(h.repo, "payments", dict(committed))
    keys.miss_next_get = True
    second = h.pay(key="abc")

    assert second.id == first.id
    assert list(h.repo.payments) == [first.id]
    assert h.wallet.hold_calls == 1
    assert len(h.billers.requests) == 1