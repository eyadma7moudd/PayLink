# Member 4 Folder Mapping

| Responsibility | Location | Notes |
|---|---|---|
| Observer and independent SMS/push retries | `src/member4/services/notifications.py` | Only Completed/Failed outcomes; initial attempt plus three retries |
| Notification persistence and template rendering | `src/member4/services/notification_persistence.py` | One idempotent record per payment/channel; stores template and result |
| HTTP provider adapters | `src/member4/services/provider_adapters.py` | Endpoint/token read from environment; no secrets committed |
| RabbitMQ publisher | `src/member4/services/rabbitmq.py` | Durable queue and persistent event messages |
| RabbitMQ notification worker | `src/member4/workers/notifications.py` | Acknowledges only after database processing succeeds |
| Reconciliation parsing/comparison | `src/member4/services/reconciliation.py` | CSV validation, duplicate detection, amount/status/missing-record differences |
| Member 4 APIs | `src/member4/api/router.py` | Block/unblock, configuration, audit, notifications, event publish, settlement upload/report, daily stats integration status |
| Member 4 service entrypoint | `src/member4/main.py` | Kept separate from shared `src/main.py` |
| Eight persistence models | `src/member4/models/entities.py` | Templates, notifications, settlement files/records, reports/differences, audit, config |
| Migration | `alembic/versions/20261211_01_member4_tables.py` | Creates the eight Member 4 tables |
| Isolated deployment | `Dockerfile.member4`, `docker-compose.member4.yml`, `requirements.member4.txt` | Compose overlay adds API, worker, RabbitMQ, and migration job without changing base Compose |
| Tests | `tests/member4/` | Observer/retry, persistence/idempotency, reconciliation, admin API |
| ADR-002 | `docs/member4/ADR-002-module-communication.md` | RabbitMQ decision and event contract |

## Existing patterns reviewed

- Strategy: fee calculation is in `src/services/fee_service.py`.
- State: payment state transitions are in `src/payments/states/`.
- Chain of Responsibility: fraud handlers are in `src/payments/fraud/handlers/`.
- Adapter / Factory: biller integration remains owned by its module; no files there were changed.
- Observer: `PaymentObserver` and `NotificationService` are in `src/member4/services/notifications.py`.

## Explicit integration gaps in the supplied repository snapshot

- The payment package has no persisted Payment model/table or final-status publisher. The payment owner must publish `payment.finalized.v1` after committing the final state.
- Reconciliation accepts a PayLink payment read-model snapshot because the repository has no Payment query model or biller association.
- FR-28 payment/fee/commission statistics cannot be calculated until the payment module exposes those persisted fields grouped by biller.
- The temporary `X-Actor-Id` / `X-Role` dependency must be replaced with the project's central authentication/authorization service before production.
- The supplied User model has no separate administrative-block flag. The current block API sets its status; the payment owner must confirm that payment authorization enforces it, or agree on a separate restriction field/table.
