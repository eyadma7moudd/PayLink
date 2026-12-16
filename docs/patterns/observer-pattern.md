# Observer Pattern — Payment Notifications

## Problem

Whenever a payment transitions to `Completed` or `Failed`, PayLink must send an SMS and a push notification (FR-22), and retry failed deliveries up to 3 times before marking them `UNDELIVERED` (FR-23). However, `PaymentService` should not import `NotificationService`, know about SMS/Push templates, or fail if the SMS provider is down (Hard Case #5).

## Before the refactoring

Without the Observer pattern, `PaymentService._apply_result` would call `notification_service.send_sms(...)` and `notification_service.send_push(...)` directly:

```python
if result.status is BillerStatus.CONFIRMED:
    self._transition(payment, PaymentEvent.BILLER_CONFIRMED)
    self._wallet.capture_hold(payment.id, payment.fee_amount, payment.agent_id)
    # Tight coupling + risky: an SMS error here could break pay()
    self._notifications.send_payment_completed(payment.customer_id, payment.reference)
```

Adding email notifications or another listener later meant editing `PaymentService` every time.

## AI prompt and critique

**Prompt used:**
> Implement the Observer pattern for PayLink notifications (`PaymentObserver` and `NotificationPaymentObserver`) subscribing to `PaymentCompleted` and `PaymentFailed` via the shared event bus. Ensure a failing SMS sender retries 3 times, becomes `UNDELIVERED`, and never reverses a completed payment.

**What the AI suggested & my critique:**
- **Raising exceptions back to the publisher:** The AI's first observer let `NotificationDeliveryError` bubble up out of `on_payment_event()`, which would crash `PaymentService.pay()` if an in-memory bus was used. We wrapped `on_payment_event()` in a `try/except` with logging and also isolated exceptions inside `InMemoryEventBus.publish()`.
- **Counting retries:** The AI marked notifications `UNDELIVERED` after 2 attempts instead of 1 initial attempt + 3 retries. We set `MAX_ATTEMPTS = 4` (1 initial send + 3 retries) so `retry_pending()` runs 3 times before marking `UNDELIVERED`.

## Final design

`PaymentObserver` (`src/notifications/observers/base.py`) defines `on_payment_event(event)`. `NotificationPaymentObserver` (`src/notifications/observers/payment_observer.py`) subscribes to `PaymentCompleted` and `PaymentFailed` on the shared `EventBus` (`src/events/bus.py`) and delegates to `NotificationService` (`src/notifications/service.py`).

## Folder mapping

- Observer interface & implementation: `src/notifications/observers/base.py`, `src/notifications/observers/payment_observer.py`
- Notification service & retry logic: `src/notifications/service.py`
- Channel senders & ports: `src/notifications/ports.py`, `src/notifications/senders.py`
- Split worker & API: `src/notifications/worker.py`, `src/notifications/router.py`
- Tests (including Hard Case #5): `tests/notifications/test_notifications_service.py`, `tests/notifications/test_notifications_api.py`
