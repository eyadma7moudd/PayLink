"""Application service for running a reconciliation report."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from src.events.contracts import AuditPort
from src.models.reconciliation_difference import ReconciliationDifference
from src.models.reconciliation_report import ReconciliationReport
from src.models.settlement_file import SettlementFile
from src.models.settlement_record import SettlementRecord
from src.payments.settlement_query import SettlementPaymentReader
from src.reconciliation.comparison import compare_settlement_records
from src.reconciliation.contracts import (
    ReconciliationDifferenceInput,
    ReconciliationReportInput,
    SettlementRecordView,
    SettlementStatus,
)
from src.reconciliation.parser import parse_settlement_csv
from src.reconciliation.ports import (
    ReconciliationDifferenceRepository,
    ReconciliationReportRepository,
    SettlementFileRepository,
    SettlementRecordRepository,
)

CAIRO = ZoneInfo("Africa/Cairo")


class ReconciliationError(Exception):
    """Base error for reconciliation application failures."""


class DuplicateSettlementFileError(ReconciliationError):
    """Raised when the same biller file has already been reconciled."""


class ReconciliationReportNotFoundError(ReconciliationError):
    """Raised when a requested report does not exist."""


class ReconciliationDifferenceNotFoundError(ReconciliationError):
    """Raised when a requested difference does not exist."""


@dataclass(frozen=True)
class ReconciliationResult:
    report: ReconciliationReport
    differences: tuple[ReconciliationDifference, ...]


class ReconciliationService:
    def __init__(
        self,
        *,
        files: SettlementFileRepository,
        records: SettlementRecordRepository,
        reports: ReconciliationReportRepository,
        differences: ReconciliationDifferenceRepository,
        payments: SettlementPaymentReader,
        audit: AuditPort,
        flush: Callable[[], None],
        commit: Callable[[], None],
        rollback: Callable[[], None],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._files = files
        self._records = records
        self._reports = reports
        self._differences = differences
        self._payments = payments
        self._audit = audit
        self._flush = flush
        self._commit = commit
        self._rollback = rollback
        self._clock = clock

    def reconcile(
        self,
        settlement: ReconciliationReportInput,
        *,
        actor_id: UUID | None,
    ) -> ReconciliationResult:
        existing = self._files.find_by_biller_date_and_name(
            settlement.biller_id,
            settlement.file_date,
            settlement.file_name,
        )
        if existing is not None:
            raise DuplicateSettlementFileError(
                f"Settlement file already exists: {settlement.file_name}"
            )

        file_id = uuid4()
        report_id = uuid4()
        settlement_file = SettlementFile(
            id=file_id,
            biller_id=settlement.biller_id,
            file_date=settlement.file_date,
            file_name=settlement.file_name,
        )
        settlement_rows = [
            SettlementRecord(
                id=uuid4(),
                settlement_file_id=file_id,
                biller_reference=record.biller_reference,
                amount=record.amount,
                status=record.status.value,
            )
            for record in settlement.records
        ]
        report = ReconciliationReport(
            id=report_id,
            settlement_file_id=file_id,
            run_date=self._clock().astimezone(CAIRO).date(),
        )

        try:
            payments = self._payments.list_for_biller_and_date(
                settlement.biller_id,
                settlement.file_date,
            )
            settlement_views = [
                SettlementRecordView(
                    id=record.id,
                    biller_reference=record.biller_reference,
                    amount=record.amount,
                    status=SettlementStatus(record.status),
                )
                for record in settlement_rows
            ]
            difference_inputs = compare_settlement_records(
                settlement_views,
                payments,
            )
            difference_rows = [
                self._to_model(report_id, difference)
                for difference in difference_inputs
            ]

            # Persist the parent settlement file first.
            self._files.add(settlement_file)
            self._flush()

            # Persist records and report before their dependent differences.
            self._records.add_many(settlement_rows)
            self._reports.add(report)
            self._flush()

            # Differences reference the report and potentially settlement records.
            self._differences.add_many(difference_rows)
            self._audit.record(
                actor_id=actor_id,
                action="RECONCILIATION_COMPLETED",
                target_type="reconciliation_report",
                target_id=str(report.id),
                reason=(
                    f"Processed {len(settlement_rows)} settlement records; "
                    f"found {len(difference_rows)} differences"
                ),
            )
            self._commit()
        except Exception:
            self._rollback()
            raise

        return ReconciliationResult(
            report=report,
            differences=tuple(difference_rows),
        )

    def reconcile_csv(
        self,
        content: str | bytes,
        *,
        biller_id: UUID,
        file_date: date,
        file_name: str,
        actor_id: UUID | None,
    ) -> ReconciliationResult:
        """Parse a CSV settlement file before entering the persistence flow."""

        records = parse_settlement_csv(content)
        return self.reconcile(
            ReconciliationReportInput(
                biller_id=biller_id,
                file_date=file_date,
                file_name=file_name,
                records=records,
            ),
            actor_id=actor_id,
        )

    def get_report(self, report_id: UUID) -> ReconciliationReport:
        report = self._reports.get(report_id)
        if report is None:
            raise ReconciliationReportNotFoundError(str(report_id))
        return report

    def list_differences(self, report_id: UUID) -> list[ReconciliationDifference]:
        self.get_report(report_id)
        return self._differences.list_for_report(report_id)

    def review_difference(
        self,
        difference_id: UUID,
        *,
        reviewed: bool,
        actor_id: UUID,
    ) -> ReconciliationDifference:
        difference = self._differences.get(difference_id)
        if difference is None:
            raise ReconciliationDifferenceNotFoundError(str(difference_id))

        try:
            difference.reviewed = reviewed
            self._audit.record(
                actor_id=actor_id,
                action="RECONCILIATION_DIFFERENCE_REVIEWED",
                target_type="reconciliation_difference",
                target_id=str(difference.id),
                reason=f"Reviewed set to {reviewed}",
            )
            self._commit()
        except Exception:
            self._rollback()
            raise
        return difference

    @staticmethod
    def _to_model(
        report_id: UUID,
        difference: ReconciliationDifferenceInput,
    ) -> ReconciliationDifference:
        return ReconciliationDifference(
            id=uuid4(),
            report_id=report_id,
            payment_id=difference.payment_id,
            settlement_record_id=difference.settlement_record_id,
            difference_type=difference.difference_type.value,
            note=difference.note,
        )
