from datetime import date
from unittest.mock import MagicMock
from uuid import uuid4

from src.models.reconciliation_report import ReconciliationReport
from src.models.settlement_file import SettlementFile
from src.models.settlement_record import SettlementRecord
from src.reconciliation.repositories import (
    SqlAlchemyReconciliationDifferenceRepository,
    SqlAlchemyReconciliationReportRepository,
    SqlAlchemySettlementFileRepository,
    SqlAlchemySettlementRecordRepository,
)


def test_settlement_file_repository_adds_without_committing():
    session = MagicMock()
    settlement_file = SettlementFile(
        biller_id=uuid4(),
        file_date=date(2026, 12, 18),
        file_name="daily.csv",
    )

    SqlAlchemySettlementFileRepository(session).add(settlement_file)

    session.add.assert_called_once_with(settlement_file)
    session.commit.assert_not_called()


def test_settlement_record_repository_adds_many_without_committing():
    session = MagicMock()
    records = [
        SettlementRecord(
            settlement_file_id=uuid4(),
            biller_reference="EC-1",
            amount="100.00",
            status="SETTLED",
        )
    ]

    SqlAlchemySettlementRecordRepository(session).add_many(records)

    session.add_all.assert_called_once_with(records)
    session.commit.assert_not_called()


def test_report_repository_uses_session_get():
    session = MagicMock()
    report_id = uuid4()
    expected = ReconciliationReport(
        settlement_file_id=uuid4(),
        run_date=date(2026, 12, 18),
    )
    session.get.return_value = expected

    result = SqlAlchemyReconciliationReportRepository(session).get(report_id)

    assert result is expected
    session.get.assert_called_once_with(ReconciliationReport, report_id)


def test_difference_repository_adds_many_without_committing():
    session = MagicMock()
    differences = []

    SqlAlchemyReconciliationDifferenceRepository(session).add_many(differences)

    session.add_all.assert_called_once_with(differences)
    session.commit.assert_not_called()
