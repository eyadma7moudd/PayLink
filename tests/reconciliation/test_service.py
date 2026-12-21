from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from src.payments.settlement_query import SettlementPaymentRecord
from src.reconciliation.contracts import (
    ReconciliationReportInput,
    SettlementRecordInput,
    SettlementStatus,
)
from src.reconciliation.service import (
    DuplicateSettlementFileError,
    ReconciliationService,
)

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


class AuditFake:
    def __init__(self):
        self.calls = []

    def record(self, **kwargs):
        self.calls.append(kwargs)


def make_input(file_name="daily.csv"):
    return ReconciliationReportInput(
        biller_id=uuid4(),
        file_date=date(2026, 12, 18),
        file_name=file_name,
        records=(
            SettlementRecordInput(
                biller_reference="EC-1",
                amount=Decimal("100.00"),
                status=SettlementStatus.SETTLED,
                row_number=2,
            ),
        ),
    )


def make_payment(biller_reference="EC-1", state="Completed"):
    return SettlementPaymentRecord(
        payment_id=uuid4(),
        reference="PL-1",
        biller_reference=biller_reference,
        bill_amount=Decimal("100.00"),
        state=state,
        created_at=NOW,
    )


def make_service(files=None):
    files = files or MagicMock()
    records = MagicMock()
    reports = MagicMock()
    differences = MagicMock()
    payments = MagicMock()
    payments.list_for_biller_and_date.return_value = [make_payment()]
    audit = AuditFake()
    service = ReconciliationService(
        files=files,
        records=records,
        reports=reports,
        differences=differences,
        payments=payments,
        audit=audit,
        flush=MagicMock(),
        commit=MagicMock(),
        rollback=MagicMock(),
        clock=lambda: NOW,
    )
    return service, files, records, reports, differences, payments, audit


def test_reconcile_persists_file_rows_report_and_audit():
    service, files, records, reports, differences, payments, audit = make_service()
    files.find_by_biller_date_and_name.return_value = None

    result = service.reconcile(make_input(), actor_id=uuid4())

    files.add.assert_called_once()
    records.add_many.assert_called_once()
    reports.add.assert_called_once_with(result.report)
    differences.add_many.assert_called_once_with([])
    payments.list_for_biller_and_date.assert_called_once()
    assert result.report.run_date == date(2026, 12, 18)
    assert audit.calls[0]["action"] == "RECONCILIATION_COMPLETED"


def test_duplicate_settlement_file_is_rejected_before_writes():
    existing = MagicMock()
    service, files, records, reports, differences, payments, audit = make_service()
    files.find_by_biller_date_and_name.return_value = existing

    with pytest.raises(DuplicateSettlementFileError):
        service.reconcile(make_input(), actor_id=None)

    files.add.assert_not_called()
    records.add_many.assert_not_called()
    reports.add.assert_not_called()
    differences.add_many.assert_not_called()
    payments.list_for_biller_and_date.assert_not_called()
    assert audit.calls == []


def test_persistence_failure_rolls_back_and_propagates():
    service, files, _records, reports, _differences, _payments, audit = make_service()
    files.find_by_biller_date_and_name.return_value = None
    reports.add.side_effect = RuntimeError("database failure")

    with pytest.raises(RuntimeError, match="database failure"):
        service.reconcile(make_input(), actor_id=None)

    service._rollback.assert_called_once()
    service._commit.assert_not_called()
    assert audit.calls == []
