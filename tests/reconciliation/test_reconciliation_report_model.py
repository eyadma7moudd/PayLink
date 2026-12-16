from datetime import date
from uuid import uuid4

from src.models.reconciliation_report import ReconciliationReport


def test_reconciliation_report_has_expected_table_and_columns():
    assert ReconciliationReport.__tablename__ == "reconciliation_reports"
    assert set(ReconciliationReport.__table__.columns.keys()) == {
        "id",
        "settlement_file_id",
        "run_date",
    }


def test_reconciliation_report_requires_unique_settlement_file_and_run_date():
    report = ReconciliationReport(
        settlement_file_id=uuid4(),
        run_date=date(2026, 12, 18),
    )

    assert report.run_date == date(2026, 12, 18)
    assert not ReconciliationReport.__table__.c.settlement_file_id.nullable
    assert ReconciliationReport.__table__.c.settlement_file_id.unique
    assert not ReconciliationReport.__table__.c.run_date.nullable


def test_reconciliation_report_points_to_settlement_files():
    foreign_keys = list(
        ReconciliationReport.__table__.c.settlement_file_id.foreign_keys
    )

    assert len(foreign_keys) == 1
    assert str(foreign_keys[0].target_fullname) == "settlement_files.id"
