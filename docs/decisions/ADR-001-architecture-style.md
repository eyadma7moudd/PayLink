# ADR-001: Architecture Style — Layered vs Hexagonal Modular Monolith

- **Status:** Accepted
- **Date:** 2026-12-16
- **Owner:** Payment Processing & Fraud Checks

## Context

PayLink is a bill-payment and digital wallet backend built by a 4-person team using FastAPI and PostgreSQL. The system has 6+ core modules (Accounts & Wallet, Fees & Commissions, Biller Catalog, Biller Integration, Payment Processing, Fraud Checks, Notifications, Reconciliation).

Our main requirements for the architecture are:
1. **Money correctness:** Zero double charges and zero negative balances, with clear transaction boundaries.
2. **Modifiability:** Adding a new biller or changing ElectroCo to v2 must not touch Payment Processing or other modules.
3. **Testability:** At least 70% line coverage on domain logic without needing a live database or live mock billers for every unit test.
4. **Evolution in Phase 2:** Notifications and Reconciliation need to evolve into event-driven / separate consumers without rewriting the core payment flow.

## Options Considered

### Option 1: Traditional Layered Modular Monolith
Each module is split into `router -> service -> repository -> models`, and `PaymentService` imports and calls `wallet_service`, `biller_adapter`, and `notification_service` directly.

- **Pros:**
  - Simple and fast to set up for a small team.
  - Less boilerplate (no extra port interfaces or adapter wrappers).
- **Cons:**
  - `PaymentService` becomes tightly coupled to SQLAlchemy models and concrete implementations of other modules.
  - Hard to unit test `PaymentService` in isolation without mocking internal service functions everywhere.
  - When ElectroCo changes or Notifications moves to a message broker, `PaymentService` imports and calls often have to change too.

### Option 2: Hexagonal (Ports & Adapters) Modular Monolith
The system runs as one FastAPI modular monolith for the core request path, but core business logic (especially `src/payments/`) depends only on abstract **Ports** (`Protocol` interfaces in `src/payments/ports.py`: `PaymentRepository`, `WalletPort`, `AccountPort`, `InquiryPort`, `BillerGateway`, `EventPublisher`). Concrete **Adapters** (`src/payments/adapters.py`, `src/payments/sql_repositories.py`) connect those ports to SQLAlchemy, Wallet/Ledger, Biller Integrations, and the Event Publisher.

- **Pros:**
  - `PaymentService` and `RefundService` are completely decoupled from database details, HTTP biller protocols, and how events are delivered.
  - Very easy to test domain logic using fast in-memory fakes (`tests/payments/fakes.py`), giving high coverage and reliable TDD.
  - Absorbs change requests easily: ElectroCo v2 only touched `src/integrations/adapters/electroco.py`, and switching from in-memory events to a message broker only requires swapping the `EventPublisher` adapter in `src/payments/dependencies.py`.
- **Cons:**
  - Extra adapter/port boilerplate (`ports.py` + `adapters.py`) compared to direct calls.
  - Team members need to agree on the port contracts early so adapters don't drift from the real modules.

*(Note: Splitting every module into separate microservices from day 1 was also ruled out because distributed transactions across Wallet, Payments, and Fraud would add unnecessary network latency and complexity for a 3-week timeline.)*

## Comparison Summary

| Criteria | Layered Monolith | Hexagonal Modular Monolith (Chosen) |
|---|---|---|
| Initial speed / simplicity | Higher | Medium (needs ports & adapters) |
| Unit testability (70%+ target) | Medium (needs monkeypatching) | High (clean in-memory fakes) |
| Biller & broker isolation | Medium | High (swappable adapters) |
| Team parallel work | Medium (tight imports) | High (clear port contracts) |

## Decision

We chose a **Hexagonal Modular Monolith** for the core orchestration (`payments` and `integrations`), while keeping simpler CRUD modules (`auth`, `billers`, `wallet`) in a clean layered structure (`router -> service -> repository`) behind those ports.

- `src/payments/ports.py` defines the boundaries between Payment Processing and Accounts/Wallet (`WalletPort`, `AccountPort`), Biller Catalog & Integrations (`InquiryPort`, `BillerGateway`), and Notifications/Events (`EventPublisher`).
- `src/payments/adapters.py` implements those ports on top of the other members' modules without modifying their code.
- Notifications and Reconciliation can consume `PaymentCompleted` and `PaymentFailed` events asynchronously via `EventPublisher` without changing `PaymentService`.

## Consequences

- **Positive:** Payment logic achieved >95% unit test coverage with fast, deterministic tests, and the ElectroCo v2 change required zero edits to `src/payments/`.
- **Negative / Risks:** We must keep `src/payments/adapters.py` and `src/payments/sql_repositories.py` covered by integration tests against a real PostgreSQL database (since unit tests mostly use in-memory fakes), and we must replace `LoggingEventPublisher` in `src/payments/dependencies.py` with the persistent event bus publisher once the split-service worker setup is wired.
