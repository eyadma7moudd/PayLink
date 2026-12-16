# Reconciliation TDD Evidence

## Scope

The reconciliation feature covers settlement CSV validation, settlement-to-
PayLink comparison, report persistence, administrator APIs, payment-event
consumption, and Docker worker execution.

The test suite contains 49 test functions and 53 pytest cases, including the
parameterized parser validation cases.

## Test-first scenarios

### 1. Domain contracts and persistence

The tests define the required settlement statuses, difference types, immutable
inputs, foreign keys, nullable references, indexes, and one-report-per-file
constraint before the service is used.

Evidence:

- `tests/reconciliation/test_contracts.py`
- `tests/reconciliation/test_settlement_file_model.py`
- `tests/reconciliation/test_settlement_record_model.py`
- `tests/reconciliation/test_reconciliation_report_model.py`
- `tests/reconciliation/test_reconciliation_difference_model.py`

### 2. Settlement parser

The parser tests cover valid rows, UTF-8 BOM input, duplicate references,
missing or unknown headers, invalid amounts, invalid statuses, missing
references, blank rows, extra values, and empty files.

Evidence:

- `tests/reconciliation/test_parser.py`

### 3. Reconciliation comparison

The comparison tests cover matching records, amount mismatches, missing
settlements, unexpected settlements, duplicate settlement rows, and status
mismatches.

### Hard Case #7

`test_settled_record_for_failed_payment_is_status_mismatch` verifies that a
settlement saying the biller received a payment is flagged when PayLink marks
the payment as `Failed`. The comparison produces a `STATUS_MISMATCH` difference
and does not change the payment state automatically.

Evidence:

- `tests/reconciliation/test_comparison.py`

### 4. Application service

The service tests verify successful persistence, duplicate-file rejection,
audit recording, and rollback when persistence fails. CSV ingestion tests also
verify that invalid files fail before repository access.

Evidence:

- `tests/reconciliation/test_service.py`
- `tests/reconciliation/test_ingestion.py`

### 5. API and event worker

API tests verify administrator access, report creation, report retrieval, and
difference review. Event tests verify in-process and persisted event
normalization, duplicate event handling, and subscriptions to both payment
outcome events.

Evidence:

- `tests/reconciliation/test_api.py`
- `tests/reconciliation/test_events.py`
- `tests/reconciliation/test_worker.py`

## Verification commands

Run the reconciliation tests:

```powershell
python -m pytest tests/reconciliation -q
```

Run Ruff against the reconciliation implementation and tests:

```powershell
ruff check src/reconciliation tests/reconciliation
```

The Docker worker configuration can be validated without starting containers:

```powershell
docker compose config --quiet
```

The full Alembic chain can be rendered without a live database:

```powershell
alembic upgrade head --sql
```
