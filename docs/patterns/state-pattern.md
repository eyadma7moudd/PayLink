# State Pattern — Payment Lifecycle

## Problem

A PayLink payment goes through several stages (`Initiated`, `FundsHeld`, `SentToBiller`, `Completed`, `Failed`, `Unknown`, `Rejected`, `Refunded`), and only specific transitions are valid (for example, `Unknown` cannot jump directly to `Refunded`, and `Completed`, `Rejected`, and `Refunded` are final). Checking all these rules in one big `if/elif` block inside `PaymentService` makes it easy to allow an illegal transition by mistake—like refunding an `Unknown` payment automatically.

## Before the refactoring

Before using the State pattern, transition validation was a single dictionary/conditional inside the payment service or helper:

```python
def move_payment(payment, next_state: str):
    if payment.state == "Initiated" and next_state in ("FundsHeld", "Rejected"):
        payment.state = next_state
    elif payment.state == "FundsHeld" and next_state == "SentToBiller":
        payment.state = next_state
    elif payment.state == "SentToBiller" and next_state in ("Completed", "Failed", "Unknown"):
        payment.state = next_state
    elif payment.state == "Unknown" and next_state in ("Completed", "Failed"):
        payment.state = next_state
    elif payment.state == "Failed" and next_state == "Refunded":
        payment.state = next_state
    else:
        raise ValueError("Invalid transition")
```

This worked for a small script, but adding new events or checking why a state couldn't transition meant reading one long `if/elif` chain, and the state logic was mixed with the service code.

## AI prompt and critique

**Prompt used:**
> Refactor the PayLink payment lifecycle into the State design pattern in Python. Include all 8 states (`Initiated`, `FundsHeld`, `SentToBiller`, `Completed`, `Failed`, `Unknown`, `Rejected`, `Refunded`), enforce only the allowed transitions from our state diagram, and keep a manager/helper so `PaymentService` can apply events and record `payment_state_history`.

**What the AI suggested & my critique:**
- **Too much coupling in state classes:** The AI's first draft put database commits, wallet calls (`hold_funds`, `release_hold`), and notification calls directly inside each `PaymentState` subclass. I rejected that because it couples pure state transition rules to SQLAlchemy sessions and external ports, making unit testing harder.
- **Missing event-to-state mapping:** The AI only accepted target state strings instead of domain events (`FRAUD_PASSED`, `BILLER_TIMEOUT`, etc.), so `payment_state_history` wouldn't have clear event names.
- **Fix applied:** Kept each `PaymentState` class small and pure (only defining `allowed_transitions()`), added `PaymentEvent` + `EVENT_TARGETS`, and kept `apply_event()` in `src/payments/lifecycle.py` to validate via `PaymentStateManager` and return a `PaymentStateHistory` row.

## Final design

Each state inherits from `PaymentState` and declares only its valid outgoing states:

```python
class PaymentState(ABC):
    name: PaymentStateName

    @abstractmethod
    def allowed_transitions(self) -> set[PaymentStateName]:
        raise NotImplementedError

    def can_transition_to(self, target: PaymentStateName) -> bool:
        return target in self.allowed_transitions()
```

For example, `SentToBillerState` allows `{COMPLETED, FAILED, UNKNOWN}`, while `CompletedState`, `RejectedState`, and `RefundedState` return an empty set `set()`.

`PaymentStateManager` looks up the current state object and checks `can_transition(current, target)`. In `src/payments/lifecycle.py`, `apply_event(payment, event)` maps `PaymentEvent` to its target state, validates the transition, updates `payment.state`, and returns the `PaymentStateHistory` entry to be saved.

## Folder mapping

- Base class & enum: `src/payments/states/base.py`
- State classes: `src/payments/states/initiated.py`, `funds_held.py`, `sent_to_biller.py`, `unknown.py`, `failed.py`, `completed.py`, `rejected.py`, `refunded.py`
- Registry & manager: `src/payments/states/__init__.py`, `src/payments/states/manager.py`
- Event mapping & lifecycle helper: `src/payments/states/events.py`, `src/payments/lifecycle.py`
- Tests: `tests/payments/test_payment_states.py`, `tests/test_lifecycle.py`
