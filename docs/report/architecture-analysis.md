# Architecture Analysis: Performance, Availability, and Modifiability

- **Scope:** Payment Processing, Wallet, Billers, and Event-Driven Services
- **Architecture:** Hexagonal Modular Monolith (`src/payments/`, `src/integrations/`) + Event-Driven Split Workers (`src/notifications/worker.py`, Reconciliation)

## 1. Performance

- **Target:** 100 payments/sec sustained against mock billers.
- **Design choices:**
  - `PaymentService.pay()` commits `SentToBiller` **before** making the HTTP/SOAP call to the biller, so database connections and row locks are never held open during slow external network calls (e.g., AquaCo 2–4s or 10s timeouts).
  - Wallet holds use short row-level locks in PostgreSQL, preventing negative balances under concurrency without locking the entire `wallets` table.
  - Notifications (SMS/Push/Email) and Reconciliation are offloaded to the event bus (`domain_events` outbox + worker), keeping the synchronous payment endpoint fast.

## 2. Availability & Resilience (Event-Driven Aspects)

- **Biller outage isolation:** A 10-second timeout on ElectroCo moves only that payment to `Unknown` (and schedules retries at 1, 5, and 15 minutes); other billers (AquaCo, TopUpNet) continue working normally.
- **Notification failure isolation (Hard Case #5):** Because `PaymentService` publishes `PaymentCompleted` / `PaymentFailed` via `EventPublisher` and `NotificationPaymentObserver` catches delivery errors, an SMS provider outage never reverses or fails a payment. Failed notifications stay `PENDING` and are retried 3 times by `NotificationService.retry_pending()` before becoming `UNDELIVERED`.
- **Crash safety:** `OutboxEventPublisher` writes `DomainEventRecord` in the same DB transaction as the payment state update, so events are preserved even if the notifications worker restarts.

## 3. Modifiability

- **Biller extensibility (Hard Case #8):** `BillerGateway` + `BillerAdapter` + `BillerAdapterFactory` isolate protocol details (REST/JSON, SOAP XML, async callbacks). Updating ElectroCo to v2 (field names, piaster conversion, HMAC signing) only touched the ElectroCo adapter, mock service, and its config/tests—zero changes to `src/payments/`.
- **Broker & audit swappability:** `EventBus` (`InMemoryEventBus` vs `PostgresEventBus`) and `AuditPort` allow swapping transport or plugging in the Audit module's `audit.record()` without changing business logic in `PaymentService` or `AccountControlService`.
