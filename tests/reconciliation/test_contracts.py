from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from src.reconciliation.contracts import (
    DifferenceType,
    ReconciliationReportInput,
    SettlementRecordInput,
    SettlementStatus,
    SettlementValidationError,
    SettlementValidationIssue,
)


def test_settlement_status_values_are_normalized():
    assert SettlementStatus.SETTLED.value == "SETTLED"
    assert SettlementStatus.FAILED.value == "FAILED"


def test_difference_types_cover_reconciliation_outcomes():
    assert {item.value for item in DifferenceType} == {
        "AMOUNT_MISMATCH",
        "STATUS_MISMATCH",
        "MISSING_SETTLEMENT",
        "UNEXPECTED_SETTLEMENT",
        "DUPLICATE_SETTLEMENT",
    }


def test_report_input_is_immutable_and_contains_normalized_records():
    record = SettlementRecordInput(
        biller_reference="EC-123",
        amount=Decimal("100.00"),
        status=SettlementStatus.SETTLED,
        row_number=2,
    )
    report = ReconciliationReportInput(
        biller_id=uuid4(),
        file_date=date(2026, 12, 18),
        file_name="electroco-2026-12-18.csv",
        records=(record,),
    )

    assert report.records == (record,)
    with pytest.raises(AttributeError):
        report.file_name = "changed.csv"


def test_validation_error_keeps_structured_issues_and_formats_message():
    error = SettlementValidationError(
        [
            SettlementValidationIssue(
                message="amount is invalid",
                row_number=4,
                field="amount",
            ),
            SettlementValidationIssue(message="status is missing"),
        ]
    )

    assert len(error.issues) == 2
    assert error.issues[0].field == "amount"
    assert str(error) == "row 4: amount is invalid; status is missing"


def test_validation_error_requires_at_least_one_issue():
    with pytest.raises(ValueError, match="At least one validation issue"):
        SettlementValidationError([])
