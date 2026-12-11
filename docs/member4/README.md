# Member 4 service

## Scope

This isolated service contains Member 4's administrative endpoints, notification consumer, reconciliation upload/reporting, persistence models, and RabbitMQ deployment overlay. It intentionally does not edit the shared `src/main.py`, shared payment files, or the original `docker-compose.yml`.

## Run with Docker

1. Copy `.env.member4.example` to `.env`, replace `CHANGE_ME` with a local database password, and configure provider credentials. The Compose overlay requires `DATABASE_URL` to be set rather than silently using a hard-coded password. Set `SMS_PROVIDER_URL`, `EMAIL_PROVIDER_URL` and `PUSH_PROVIDER_URL` plus their tokens to real provider endpoints for delivery.
2. Run: `docker compose -f docker-compose.yml -f docker-compose.member4.yml up --build`.

The Member 4 API listens on port 8001; RabbitMQ management is available on port 15672. Run the migration from the project root with the same environment: `alembic upgrade head`.

## Authentication integration

The repository does not yet expose a shared authentication dependency. The Member 4 routes temporarily require `X-Actor-Id` and `X-Role` headers. This is an explicit integration seam, not a replacement for the project's real authentication/authorization system. Block/unblock is restricted to `support`; other admin operations accept `admin` or `support`.

## Payment event contract

`POST /api/v1/admin/events/payment-finalized` accepts an event with `event_id`, `payment_reference`, `status`, `recipients`, and optional `details`. Status must be `Completed` or `Failed`; recipients may include `sms`, `email` and `push`; each channel is delivered and persisted independently. The payment module must call the publisher after the final status has been committed.

## Reconciliation contract

`POST /api/v1/admin/reconciliation/upload` accepts a CSV file with columns `payment_reference,amount,status`, a `biller_code`, a `business_date`, and the PayLink payment read-model snapshot. The snapshot is required because this repository snapshot has no Payment table/model or biller payment read API. A missing/mismatched record is retained as a report difference, not silently discarded.

## Known integration blockers

- Payment model/read model and biller association are absent from the supplied branch, so FR-28 fee/commission/payment totals cannot be truthfully computed yet.
- The shared payment code must call the RabbitMQ publisher after committing final status. No shared payment source file was changed in this branch.
- Replace the temporary header-based role dependency with the project's central authorization dependency before production.
- Add event-id idempotency and dead-letter queue before production.
