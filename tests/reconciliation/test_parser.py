from decimal import Decimal

import pytest

from src.reconciliation.contracts import SettlementStatus, SettlementValidationError
from src.reconciliation.parser import parse_settlement_csv


def test_parse_valid_csv_into_normalized_records():
    records = parse_settlement_csv(
        "biller_reference,amount,status\nEC-1,100.00,SETTLED\nEC-2,50.50,failed\n"
    )

    assert len(records) == 2
    assert records[0].biller_reference == "EC-1"
    assert records[0].amount == Decimal("100.00")
    assert records[0].status is SettlementStatus.SETTLED
    assert records[1].status is SettlementStatus.FAILED
    assert records[1].row_number == 3


def test_parse_accepts_utf8_bom_and_bytes():
    records = parse_settlement_csv(
        b"\xef\xbb\xbfbiller_reference,amount,status\nEC-1,1.00,SETTLED\n"
    )

    assert records[0].biller_reference == "EC-1"


def test_parse_preserves_duplicate_references():
    records = parse_settlement_csv(
        "biller_reference,amount,status\nEC-1,100.00,SETTLED\nEC-1,100.00,SETTLED\n"
    )

    assert [record.biller_reference for record in records] == ["EC-1", "EC-1"]


def test_parse_rejects_missing_and_unknown_headers():
    with pytest.raises(SettlementValidationError) as error:
        parse_settlement_csv("biller_reference,amount,provider\nEC-1,100.00,X\n")

    messages = str(error.value)
    assert "Missing required columns: status" in messages
    assert "Unknown columns: provider" in messages


@pytest.mark.parametrize(
    "row,field",
    [
        ("EC-1,-1.00,SETTLED", "amount"),
        ("EC-1,1.001,SETTLED", "amount"),
        ("EC-1,not-money,SETTLED", "amount"),
        ("EC-1,1.00,UNKNOWN", "status"),
        (",1.00,SETTLED", "biller_reference"),
    ],
)
def test_parse_reports_row_level_validation_errors(row, field):
    with pytest.raises(SettlementValidationError) as error:
        parse_settlement_csv(
            "biller_reference,amount,status\n" + row + "\n"
        )

    issue = next(issue for issue in error.value.issues if issue.field == field)
    assert issue.row_number == 2


def test_parse_rejects_blank_rows_and_extra_values():
    with pytest.raises(SettlementValidationError) as error:
        parse_settlement_csv(
            "biller_reference,amount,status\n\nEC-1,1.00,SETTLED,EXTRA\n"
        )

    assert "Blank data row is not allowed" in str(error.value)
    assert "more values than the header" in str(error.value)


def test_parse_rejects_empty_file():
    with pytest.raises(SettlementValidationError, match="header row is required"):
        parse_settlement_csv("")
