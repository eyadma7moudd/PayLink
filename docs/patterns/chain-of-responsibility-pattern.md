# Chain of Responsibility Pattern — Fraud Checks

## Problem

Before PayLink holds money or calls a biller, every payment must pass multiple fraud and limit checks (FR-18 and FR-19):
1. Is the customer account currently blocked?
2. Is the bill amount within the single-payment min/max (5 – 10,000 EGP)?
3. Would this payment exceed the daily limit (5,000 EGP for `BASIC`, 30,000 EGP for `VERIFIED`)?
4. Did the customer make more than 5 attempts in the last 60 seconds (if so, block for 10 minutes)?

Putting all of these in one function makes it hard to add, reorder, or test each rule independently.

## Before the refactoring

Without Chain of Responsibility, all checks lived in one big method in `PaymentService`:

```python
def check_fraud(account, bill_amount, total_amount, daily_total, recent_attempts, now):
    if account.blocked_until and account.blocked_until > now:
        return False, "Account is blocked"
    if bill_amount < Decimal("5.00") or bill_amount > Decimal("10000.00"):
        return False, "Amount outside allowed range"
    limit = Decimal("30000.00") if account.verification_level == "VERIFIED" else Decimal("5000.00")
    if daily_total + total_amount > limit:
        return False, "Daily limit exceeded"
    if recent_attempts >= 5:
        return False, "Too many attempts"
    return True, None
```

Every time a limit rule or rejection reason changed, we had to edit the same function and re-test everything together. Also, velocity blocking needed to pass back a `block_until` timestamp, which made the return tuple messy.

## AI prompt and critique

**Prompt used:**
> Refactor these PayLink fraud checks into a Chain of Responsibility pattern (`AccountBlockedHandler`, `PaymentLimitsHandler`, `DailyLimitHandler`, `VelocityHandler`). Use a `FraudContext` dataclass and return a `FraudResult` with `allowed`, `reason`, and optional `block_until`.

**What the AI suggested & my critique:**
- **DB queries inside handlers:** The AI originally passed a SQLAlchemy `Session` into each handler so `DailyLimitHandler` and `VelocityHandler` could query `payments` themselves. I rejected that because it mixes SQL queries with business rules and makes unit testing slow. Instead, `PaymentService._run_fraud_checks` gathers `daily_total` and `recent_attempts` once into `FraudContext` and passes it through the chain.
- **Wrong check order:** The AI put `PaymentLimitsHandler` before `AccountBlockedHandler`. We changed the order in `build_fraud_chain()` so a blocked account is rejected immediately without running the rest of the chain.
- **Hardcoded numbers:** The AI hardcoded `5000`, `30000`, and `5` inside the handlers. We moved those into `FraudLimits` (`src/fraud/limits.py`) so they can be configured in one place (and later read from `config_settings`).

## Final design

`FraudHandler` (`src/fraud/handlers/base.py`) handles the chaining logic:

```python
class FraudHandler(ABC):
    def __init__(self):
        self._next_handler: FraudHandler | None = None

    def set_next(self, handler: "FraudHandler") -> "FraudHandler":
        self._next_handler = handler
        return handler

    def handle(self, context: FraudContext) -> FraudResult:
        result = self.check(context)
        if not result.allowed:
            return result
        if self._next_handler:
            return self._next_handler.handle(context)
        return FraudResult(allowed=True)

    @abstractmethod
    def check(self, context: FraudContext) -> FraudResult:
        raise NotImplementedError
```

`build_fraud_chain()` wires the four handlers in order:
`AccountBlockedHandler -> PaymentLimitsHandler -> DailyLimitHandler -> VelocityHandler`.
If any handler returns `FraudResult(allowed=False, reason=...)`, the chain stops immediately and returns that reason.

## Folder mapping

- Base handler, context & result: `src/fraud/handlers/base.py`
- Configurable limits: `src/fraud/limits.py`
- Concrete handlers: `src/fraud/handlers/account_blocked.py`, `payment_limits.py`, `daily_limit.py`, `velocity.py`
- Chain builder: `src/fraud/handlers/chain.py`
- Tests: `tests/fraud/test_fraud_handlers.py`, `tests/fraud/test_fraud_chain.py`
