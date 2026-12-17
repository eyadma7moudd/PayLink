"""CSV settlement-file parser and validation boundary."""

import csv
import io
from decimal import Decimal, InvalidOperation

from src.reconciliation.contracts import (
    SettlementRecordInput,
    SettlementStatus,
    SettlementValidationError,
    SettlementValidationIssue,
)

EXPECTED_COLUMNS = ("biller_reference", "amount", "status")
_EXPECTED_COLUMN_SET = set(EXPECTED_COLUMNS)
_MONEY_QUANTUM = Decimal("0.01")


def parse_settlement_csv(content: str | bytes) -> tuple[SettlementRecordInput, ...]:
    """Parse and validate a UTF-8 CSV settlement file.

    Duplicate references are intentionally preserved. They are valid evidence
    for the reconciliation stage to flag as duplicate settlement rows.
    """

    text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    issues: list[SettlementValidationIssue] = []

    try:
        reader = csv.DictReader(
            io.StringIO(text, newline=""),
            strict=True,
        )
        fieldnames = reader.fieldnames
        if fieldnames is None:
            raise SettlementValidationError(
                [SettlementValidationIssue("CSV header row is required")]
            )

        normalized_headers = [header.strip() for header in fieldnames]
        if len(normalized_headers) != len(set(normalized_headers)):
            issues.append(
                SettlementValidationIssue("CSV contains duplicate column names")
            )

        missing = _EXPECTED_COLUMN_SET - set(normalized_headers)
        unknown = set(normalized_headers) - _EXPECTED_COLUMN_SET
        if missing:
            issues.append(
                SettlementValidationIssue(
                    f"Missing required columns: {', '.join(sorted(missing))}"
                )
            )
        if unknown:
            issues.append(
                SettlementValidationIssue(
                    f"Unknown columns: {', '.join(sorted(unknown))}"
                )
            )

        if issues:
            raise SettlementValidationError(issues)

        for row_number, line in enumerate(text.splitlines()[1:], start=2):
            if not line.strip():
                issues.append(
                    SettlementValidationIssue(
                        "Blank data row is not allowed",
                        row_number=row_number,
                    )
                )

        records: list[SettlementRecordInput] = []
        for row_number, row in enumerate(reader, start=2):
            row_issues, record = _parse_row(row, row_number)
            issues.extend(row_issues)
            if record is not None:
                records.append(record)

        if not records and not issues:
            issues.append(
                SettlementValidationIssue("CSV must contain at least one data row")
            )
    except csv.Error as exc:
        issues.append(SettlementValidationIssue(f"Malformed CSV: {exc}"))

    if issues:
        raise SettlementValidationError(issues)
    return tuple(records)


def _parse_row(
    row: dict[str | None, str | list[str] | None],
    row_number: int,
) -> tuple[list[SettlementValidationIssue], SettlementRecordInput | None]:
    issues: list[SettlementValidationIssue] = []
    if None in row:
        issues.append(
            SettlementValidationIssue(
                "Row contains more values than the header",
                row_number=row_number,
            )
        )

    values = {
        key: value.strip()
        for key, value in row.items()
        if key is not None and isinstance(value, str)
    }
    if not any(values.values()):
        issues.append(
            SettlementValidationIssue("Blank data row is not allowed", row_number)
        )
        return issues, None

    reference = values.get("biller_reference", "")
    amount_text = values.get("amount", "")
    status_text = values.get("status", "").upper()

    if not reference:
        issues.append(
            SettlementValidationIssue(
                "Biller reference is required",
                row_number,
                "biller_reference",
            )
        )
    elif len(reference) > 100:
        issues.append(
            SettlementValidationIssue(
                "Biller reference must be at most 100 characters",
                row_number,
                "biller_reference",
            )
        )

    amount: Decimal | None = None
    try:
        amount = Decimal(amount_text)
        if not amount.is_finite() or amount <= 0:
            raise ValueError
        if amount != amount.quantize(_MONEY_QUANTUM):
            raise ValueError
    except (InvalidOperation, ValueError):
        issues.append(
            SettlementValidationIssue(
                "Amount must be a positive decimal with at most two places",
                row_number,
                "amount",
            )
        )

    try:
        status = SettlementStatus(status_text)
    except ValueError:
        issues.append(
            SettlementValidationIssue(
                "Status must be SETTLED or FAILED",
                row_number,
                "status",
            )
        )
        status = None

    if issues or amount is None or status is None:
        return issues, None
    return (
        issues,
        SettlementRecordInput(
            biller_reference=reference,
            amount=amount,
            status=status,
            row_number=row_number,
        ),
    )
