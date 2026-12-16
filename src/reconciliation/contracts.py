"""Pure reconciliation domain contracts.

These types are deliberately independent from SQLAlchemy and FastAPI so the
parser and reconciliation service can be tested without infrastructure.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from uuid import UUID


class SettlementStatus(str, Enum):
    """Normalized statuses accepted from a biller's settlement file."""

    SETTLED = "SETTLED"
    FAILED = "FAILED"


class DifferenceType(str, Enum):
    """Reasons why a settlement record and PayLink record differ."""

    AMOUNT_MISMATCH = "AMOUNT_MISMATCH"
    STATUS_MISMATCH = "STATUS_MISMATCH"
    MISSING_SETTLEMENT = "MISSING_SETTLEMENT"
    UNEXPECTED_SETTLEMENT = "UNEXPECTED_SETTLEMENT"
    DUPLICATE_SETTLEMENT = "DUPLICATE_SETTLEMENT"


@dataclass(frozen=True)
class SettlementValidationIssue:
    """A precise validation problem found in a settlement file."""

    message: str
    row_number: int | None = None
    field: str | None = None


class SettlementValidationError(ValueError):
    """Raised when a settlement file cannot be safely processed."""

    def __init__(self, issues: list[SettlementValidationIssue]) -> None:
        if not issues:
            raise ValueError("At least one validation issue is required")
        self.issues = tuple(issues)
        super().__init__(self._format_message())

    def _format_message(self) -> str:
        return "; ".join(
            issue.message
            if issue.row_number is None
            else f"row {issue.row_number}: {issue.message}"
            for issue in self.issues
        )


@dataclass(frozen=True)
class SettlementRecordInput:
    """One normalized settlement row before database persistence."""

    biller_reference: str
    amount: Decimal
    status: SettlementStatus
    row_number: int


@dataclass(frozen=True)
class SettlementRecordView:
    """A persisted settlement row exposed to the comparison service."""

    id: UUID
    biller_reference: str
    amount: Decimal
    status: SettlementStatus


@dataclass(frozen=True)
class ReconciliationReportInput:
    """Normalized settlement file metadata and its records."""

    biller_id: UUID
    file_date: date
    file_name: str
    records: tuple[SettlementRecordInput, ...]


@dataclass(frozen=True)
class ReconciliationDifferenceInput:
    """A difference ready to be persisted in a reconciliation report."""

    difference_type: DifferenceType
    note: str
    payment_id: UUID | None = None
    settlement_record_id: UUID | None = None
