"""Hard case #4: two simultaneous payments compete for insufficient funds."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from src.payments.ports import InsufficientFundsError
from tests.payments.fakes import FakeWallet
from tests.payments.test_payment_service import Harness


class LockingFakeWallet(FakeWallet):
    """Simulates PostgreSQL SELECT ... FOR UPDATE row locking on the wallet."""

    def __init__(self, balance=Decimal("400.00")):
        super().__init__(balance=balance)
        self._lock = threading.Lock()

    def hold_funds(self, customer_id, payment_id, amount):
        with self._lock:
            time.sleep(0.02)  # widen the overlap window for concurrent threads
            if amount > self.balance:
                self.hold_calls += 1
                raise InsufficientFundsError()
            super().hold_funds(customer_id, payment_id, amount)


def test_hard_case_4_simultaneous_payments_only_one_succeeds_balance_never_negative():
    wallet = LockingFakeWallet(balance=Decimal("400.00"))
    h = Harness()
    h.wallet = wallet
    h.service._wallet = wallet
    inq_one = h.new_inquiry(Decimal("350.00"), Decimal("2.50"))
    inq_two = h.new_inquiry(Decimal("350.00"), Decimal("2.50"))

    barrier = threading.Barrier(2)

    def submit(key: str, inquiry):
        barrier.wait()
        return h.pay(key=key, inquiry=inquiry)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(submit, "concurrent-1", inq_one)
        f2 = pool.submit(submit, "concurrent-2", inq_two)
        p1, p2 = f1.result(), f2.result()

    states = sorted([p1.state, p2.state])
    assert states == ["Completed", "Rejected"]

    rejected = p1 if p1.state == "Rejected" else p2
    assert "Insufficient" in (rejected.rejection_reason or "")

    assert wallet.balance == Decimal("47.50")
    assert wallet.balance >= Decimal("0.00")
    assert len(wallet.captured) == 1
    assert len(h.billers.requests) == 1
