# ADR-002: Module Communication

- **Status:** Accepted for the Member 4 isolated deployment; payment-module integration remains required.
- **Owner:** Member 4
- **Decision date:** 11 December 2026

## Context

Payment processing must not wait for SMS or push providers. A provider outage must not roll back a completed payment. Notifications and reconciliation must be independently deployable. The supplied repository does not currently contain a persisted Payment model/table or a payment-event publisher, so the payment module must publish the agreed event contract when integrated.

## Decision

Use RabbitMQ with a durable queue named `paylink.payment.finalized.v1`. The payment module publishes a JSON event containing `event_id`, `payment_reference`, `status`, `recipients` (`sms` and `push`), and optional `details`. Only `Completed` and `Failed` are accepted. `Unknown` is never a customer outcome event. The API publisher confirms delivery to RabbitMQ; the worker consumes the queue and independently attempts SMS and push delivery.

The worker persists one notification record per channel. Each channel gets one initial attempt and up to three additional attempts. Provider failures are recorded as `Undelivered` after the retry limit and do not change payment status. Settlement ingestion runs through the reconciliation API and persists the uploaded file, rows, report, and differences.

## Alternatives considered

1. **Synchronous direct provider calls:** rejected because provider latency/outage would couple payment processing to notification delivery.
2. **In-process Observer only:** retained for unit tests, rejected for production because it is not durable and cannot support split services.
3. **Redis Streams:** not selected because the Member 4 deployment already defines RabbitMQ as the durable queue and it provides publisher confirms, durable queues, acknowledgements, and dead-letter extension points.

## Consequences and operational notes

- Notification processing is asynchronous and isolated from payment processing.
- The queue is durable and messages are persistent; consumer acknowledgement occurs after the database operation completes.
- Provider URLs and tokens are environment configuration and must not be committed.
- Production hardening still needs a dead-letter queue, bounded exponential backoff, and an idempotency constraint on event ID. The current notification schema is keyed by payment reference/channel, so duplicate event suppression must be completed with the payment integration.
- Reconciliation currently accepts a PayLink payment read-model snapshot with the settlement upload because the supplied codebase has no Payment persistence model. The payment-module owner must provide that read model or a stable query contract before production integration.
