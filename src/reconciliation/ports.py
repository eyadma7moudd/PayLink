"""Persistence ports for the Reconciliation module."""

from datetime import date
from typing import Protocol
from uuid import UUID

from src.models.reconciliation_difference import ReconciliationDifference
from src.models.reconciliation_report import ReconciliationReport
from src.models.settlement_file import SettlementFile
from src.models.settlement_record import SettlementRecord


class SettlementFileRepository(Protocol):
    def add(self, settlement_file: SettlementFile) -> None: ...

    def get(self, file_id: UUID) -> SettlementFile | None: ...

    def find_by_biller_date_and_name(
        self,
        biller_id: UUID,
        file_date: date,
        file_name: str,
    ) -> SettlementFile | None: ...


class SettlementRecordRepository(Protocol):
    def add_many(self, records: list[SettlementRecord]) -> None: ...

    def list_for_file(self, file_id: UUID) -> list[SettlementRecord]: ...

    def find_by_file_and_reference(
        self,
        file_id: UUID,
        biller_reference: str,
    ) -> list[SettlementRecord]: ...


class ReconciliationReportRepository(Protocol):
    def add(self, report: ReconciliationReport) -> None: ...

    def get(self, report_id: UUID) -> ReconciliationReport | None: ...

    def get_by_file(self, file_id: UUID) -> ReconciliationReport | None: ...


class ReconciliationDifferenceRepository(Protocol):
    def add_many(self, differences: list[ReconciliationDifference]) -> None: ...

    def get(self, difference_id: UUID) -> ReconciliationDifference | None: ...

    def list_for_report(
        self, report_id: UUID
    ) -> list[ReconciliationDifference]: ...
