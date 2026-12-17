from datetime import date
from uuid import uuid4

import pytest

from src.reconciliation.contracts import SettlementValidationError
from tests.reconciliation.test_service import make_service


def test_reconcile_csv_parses_and_persists_valid_content():
    service, files, records, reports, differences, payments, audit = make_service()
    files.find_by_biller_date_and_name.return_value = None

    result = service.reconcile_csv(
        "biller_reference,amount,status\nEC-1,100.00,SETTLED\n",
        biller_id=uuid4(),
        file_date=date(2026, 12, 18),
        file_name="daily.csv",
        actor_id=None,
    )

    assert result.report.run_date == date(2026, 12, 18)
    files.add.assert_called_once()
    records.add_many.assert_called_once()
    reports.add.assert_called_once()
    differences.add_many.assert_called_once_with([])
    payments.list_for_biller_and_date.assert_called_once()
    assert audit.calls[0]["action"] == "RECONCILIATION_COMPLETED"


def test_reconcile_csv_rejects_invalid_content_before_repository_access():
    service, files, records, reports, differences, payments, audit = make_service()

    with pytest.raises(SettlementValidationError):
        service.reconcile_csv(
            "biller_reference,amount,status\nEC-1,invalid,SETTLED\n",
            biller_id=uuid4(),
            file_date=date(2026, 12, 18),
            file_name="invalid.csv",
            actor_id=None,
        )

    files.find_by_biller_date_and_name.assert_not_called()
    records.add_many.assert_not_called()
    reports.add.assert_not_called()
    differences.add_many.assert_not_called()
    payments.list_for_biller_and_date.assert_not_called()
    assert audit.calls == []


def test_reconcile_csv_accepts_bytes_content():
    service, files, records, _reports, _differences, _payments, _audit = make_service()
    files.find_by_biller_date_and_name.return_value = None

    service.reconcile_csv(
        b"biller_reference,amount,status\nEC-1,100.00,SETTLED\n",
        biller_id=uuid4(),
        file_date=date(2026, 12, 18),
        file_name="daily.csv",
        actor_id=None,
    )

    records.add_many.assert_called_once()
