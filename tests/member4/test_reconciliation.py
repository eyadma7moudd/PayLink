from decimal import Decimal
import pytest

from src.member4.services.reconciliation import parse_settlement_csv, reconcile


def test_reconciliation_flags_status_mismatch_and_missing_paylink():
    rows = parse_settlement_csv("payment_reference,amount,status\nP1,10.00,Completed\nP2,5.00,Completed\n")
    result = reconcile(rows, {"P1": {"amount": "10", "status": "Failed"}})
    assert result["matched_rows"] == 0
    assert {item["difference_type"] for item in result["differences"]} == {"STATUS_MISMATCH", "MISSING_IN_PAYLINK"}


def test_malformed_settlement_is_rejected():
    with pytest.raises(ValueError, match="missing columns"):
        parse_settlement_csv("ref,total\nP1,1\n")


def test_duplicate_rows_are_flagged_not_double_counted():
    rows = parse_settlement_csv("payment_reference,amount,status\nP1,10,Completed\nP1,10,Completed\n")
    result = reconcile(rows, {"P1": {"amount": Decimal("10"), "status": "Completed"}})
    assert result["matched_rows"] == 1
    assert result["difference_rows"] == 1
    assert result["differences"][0]["difference_type"] == "DUPLICATE_SETTLEMENT"
