# ADR-003: Data Ownership — Module-Based Ownership vs Shared Data Access

- **Status:** Proposed
- **Date:** 2026-12-16
- **Owner:** Accounts, Wallet, Ledger, Fees & Commissions

## Context

PayLink is a digital wallet and bill-payment system built using FastAPI and PostgreSQL.

The system contains multiple business modules, including Accounts, Wallet, Ledger, Fees, Commissions, Payment Processing, Biller Integration, Notifications, and Reconciliation.

Since these modules interact with shared business data, unclear ownership could lead to multiple modules modifying the same records, creating inconsistent financial information and tight coupling.

For example, Payment Processing needs to reserve and capture wallet funds, but it should not directly modify wallet balances or ledger entries.

We therefore need clear ownership boundaries that define which module is responsible for creating, updating, and managing each data entity.

## Options Considered

### Option 1: Shared Data Ownership

All modules can directly access and modify database entities belonging to other modules.

**Advantages:**
- Simple initial implementation.
- Fewer interfaces and service calls.
- Convenient for a small application.

**Disadvantages:**
- Multiple modules can modify the same data.
- Increases coupling between modules.
- Makes financial consistency harder to maintain.
- Changes to one module may break other modules.

### Option 2: Centralized Data Management

A single central module manages all database entities and handles modifications requested by other modules.

**Advantages:**
- Centralized data access and validation.
- Easier to enforce common database policies.
- One place to manage data modifications.

**Disadvantages:**
- Creates a central bottleneck.
- Concentrates too many responsibilities in one module.
- Makes independent module development more difficult.
- Reduces modularity and maintainability.

### Option 3: Module-Based Data Ownership (Selected)

Each module owns its business entities and exposes controlled interfaces for other modules to interact with its data.

Other modules cannot directly modify records owned by another module.

**Advantages:**
- Clear responsibility for data management.
- Reduced coupling between modules.
- Better financial consistency.
- Easier testing and maintenance.
- Supports future extraction of modules into independent services.

**Disadvantages:**
- Requires clearly defined interfaces.
- Introduces additional coordination between modules.
- Cross-module operations require careful transaction management.

## Comparison Summary

| Criteria | Shared Ownership | Centralized Management | Module-Based Ownership |
|---|---|---|---|
| Initial simplicity | High | Medium | Medium |
| Data consistency | Low | High | High |
| Module independence | Low | Low | High |
| Maintainability | Low | Medium | High |
| Scalability | Low | Medium | High |

## Decision

We selected **Module-Based Data Ownership**.

Each module is the authoritative owner of its business data and is responsible for validating and managing modifications.

The proposed ownership boundaries are:

| Module | Owned Data |
|---|---|
| Accounts & Authentication (M1) | Users, OTP codes, verification requests |
| Wallet & Ledger (M1) | Wallets, ledger entries, holds, top-ups |
| Fees & Commissions (M1) | Fee rules, promotions, commissions, fee-related configuration settings |
| Payment Processing (M2) | Payments, payment state history, idempotency keys, refund requests |
| Biller Catalog & Integration (M3) | Billers, biller services, bill inquiries, callback logs |
| Notifications (M4) | Notifications, message templates |
| Shared Infrastructure | Audit logs and domain event/outbox records |

**Reconciliation:** Reconciliation consumes payment and financial events and accesses required payment information through defined query interfaces. Dedicated reconciliation persistence models are not currently present in the repository. If introduced, their ownership should belong to the Reconciliation module.

**Configuration note:** `ConfigSetting` is provisionally assigned to Fees & Commissions because of its relationship to fee configuration. If it is used for general system-wide settings, its ownership should instead be assigned to shared infrastructure.

## Ownership Rules

### 1. Single Ownership

Every business entity has one authoritative owning module.

Only that module can create, update, or delete its records.

### 2. Financial Data Protection

The Wallet and Ledger modules own wallet balances and financial records.

Payment Processing must request operations through the Wallet interface instead of directly modifying wallet or ledger records.

### 3. Cross-Module Communication

Modules interact through defined ports and adapters, consistent with ADR-001.

For asynchronous communication, modules publish domain events through the shared event bus, consistent with ADR-002.

### 4. Read Access

Other modules may need information from another module.

Such access must use explicitly defined query interfaces or read-only contracts rather than directly depending on another module's internal database models.

### 5. Database Organization

PayLink currently uses a shared PostgreSQL database.

Module-based ownership does not require a separate database for every module. It establishes logical ownership boundaries within the shared database.

### 6. Shared Infrastructure

Audit logging and event publishing are shared infrastructure capabilities.

Business modules can generate audit records and publish domain events, but they should not directly modify the internal records of other modules.

## Consequences

**Positive:**
- Clear responsibility for every business entity.
- Financial operations remain controlled by the Wallet and Ledger modules.
- Payment Processing is independent of internal wallet database implementations.
- Notifications and Reconciliation can consume events without directly modifying payment records.
- Modules become easier to test and maintain.

**Negative:**
- Interfaces must be maintained between modules.
- Cross-module transactions require careful coordination.
- Asynchronous consumers may temporarily observe eventual consistency.

## Final Decision

PayLink will use module-based data ownership within its Hexagonal Modular Monolith architecture.

Each module owns and manages its business data and exposes controlled interfaces for other modules.

This decision supports financial consistency, reduces coupling, and provides a foundation for future architectural evolution.