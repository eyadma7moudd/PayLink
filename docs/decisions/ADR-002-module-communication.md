# ADR-002: Module Communication — Direct Calls vs Event Bus / Message Broker

- **Status:** Accepted
- **Date:** 2026-12-16
- **Owner:** Payment Processing & Notifications

## Context

In PayLink, when a payment finishes (`PaymentCompleted`) or fails (`PaymentFailed`), several downstream things happen:
1. Customer notifications (SMS + Push) are sent and retried if the SMS provider is down.
2. Nightly reconciliation and reporting track completed/failed outcomes.
3. Payment Processing itself must stay fast and resilient: an SMS gateway outage must **never** slow down or roll back a completed payment (Hard Case #5).

At the same time, some steps **must** happen synchronously before returning a response to the user: fraud checks, holding wallet funds, and calling the live biller.

## Options Considered

### Option 1: Direct Synchronous Calls Everywhere
`PaymentService` calls `NotificationService.notify(...)` directly inside `pay()`.

- **Pros:**
  - Simple to trace in one call stack.
  - No extra event-bus or worker code.
- **Cons:**
  - If the SMS provider is slow or throws an error, `pay()` either slows down or risks failing after money was already captured.
  - Tightly couples `src/payments/` to `src/notifications/` and `src/reconciliation/`.
  - Cannot run Notifications as a separate worker service in Docker Compose.

### Option 2: Hybrid — Synchronous Core + Shared Event Bus (`publish` / `subscribe`)
- **Synchronous (via Ports):** Fraud checks, wallet `hold_funds` / `capture_hold` / `release_hold`, and live biller calls stay synchronous because the payment response depends on them immediately.
- **Asynchronous (via Event Bus):** `PaymentService` publishes `PaymentCompleted` and `PaymentFailed` through `EventPublisher` (`OutboxEventPublisher` -> `domain_events` table / `PostgresEventBus` in production, `InMemoryEventBus` in unit tests). Split workers (`src/notifications/worker.py` and Reconciliation) subscribe and consume events independently.

- **Pros:**
  - Notification failures are isolated: a broken SMS provider never reverses a payment.
  - Notifications and Reconciliation can run as separate containers in Docker Compose without adding heavy broker infrastructure if Postgres is already running (and `EventBus` can also be swapped for Redis Streams later).
  - Adding a new subscriber (e.g., analytics) requires zero edits to `PaymentService`.
- **Cons:**
  - Eventual consistency: SMS/Push delivery happens a moment after the HTTP response.
  - Requires a worker loop (`src/notifications/worker.py`) and an outbox/event table (`domain_events`).

## Decision

We chose **Option 2 (Hybrid: Synchronous Ports for money/biller steps, Shared Event Bus for Notifications and Reconciliation)**.

- Shared bus & contracts live in `src/events/` (`publish()`, `subscribe()`, `InMemoryEventBus`, `PostgresEventBus`).
- `OutboxEventPublisher` in `src/payments/dependencies.py` writes `DomainEventRecord` in the same DB transaction as the payment state update, so events are never lost if the worker restarts.
- Read-only cross-module queries (like Reconciliation reading payment statuses) use explicit query ports (`src/payments/settlement_query.py`) instead of direct table imports.
