"""SQLAlchemy repository adapters for reconciliation persistence."""

from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.reconciliation_difference import ReconciliationDifference
from src.models.reconciliation_report import ReconciliationReport
from src.models.settlement_file import SettlementFile
from src.models.settlement_record import SettlementRecord


class SqlAlchemySettlementFileRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, settlement_file: SettlementFile) -> None:
        self._session.add(settlement_file)

    def get(self, file_id: UUID) -> SettlementFile | None:
        return self._session.get(SettlementFile, file_id)

    def find_by_biller_date_and_name(
        self,
        biller_id: UUID,
        file_date: date,
        file_name: str,
    ) -> SettlementFile | None:
        statement = select(SettlementFile).where(
            SettlementFile.biller_id == biller_id,
            SettlementFile.file_date == file_date,
            SettlementFile.file_name == file_name,
        )
        return self._session.scalar(statement)


class SqlAlchemySettlementRecordRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_many(self, records: list[SettlementRecord]) -> None:
        self._session.add_all(records)

    def list_for_file(self, file_id: UUID) -> list[SettlementRecord]:
        statement = (
            select(SettlementRecord)
            .where(SettlementRecord.settlement_file_id == file_id)
            .order_by(SettlementRecord.id)
        )
        return list(self._session.scalars(statement).all())

    def find_by_file_and_reference(
        self,
        file_id: UUID,
        biller_reference: str,
    ) -> list[SettlementRecord]:
        statement = (
            select(SettlementRecord)
            .where(
                SettlementRecord.settlement_file_id == file_id,
                SettlementRecord.biller_reference == biller_reference,
            )
            .order_by(SettlementRecord.id)
        )
        return list(self._session.scalars(statement).all())


class SqlAlchemyReconciliationReportRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, report: ReconciliationReport) -> None:
        self._session.add(report)

    def get(self, report_id: UUID) -> ReconciliationReport | None:
        return self._session.get(ReconciliationReport, report_id)

    def get_by_file(self, file_id: UUID) -> ReconciliationReport | None:
        statement = select(ReconciliationReport).where(
            ReconciliationReport.settlement_file_id == file_id
        )
        return self._session.scalar(statement)


class SqlAlchemyReconciliationDifferenceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_many(self, differences: list[ReconciliationDifference]) -> None:
        self._session.add_all(differences)

    def get(self, difference_id: UUID) -> ReconciliationDifference | None:
        return self._session.get(ReconciliationDifference, difference_id)

    def list_for_report(
        self, report_id: UUID
    ) -> list[ReconciliationDifference]:
        statement = (
            select(ReconciliationDifference)
            .where(ReconciliationDifference.report_id == report_id)
            .order_by(ReconciliationDifference.id)
        )
        return list(self._session.scalars(statement).all())
