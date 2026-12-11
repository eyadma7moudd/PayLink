"""CSV settlement validation and deterministic reconciliation helpers."""
import csv
from collections import Counter
from decimal import Decimal, InvalidOperation
from io import StringIO

REQUIRED_COLUMNS = {"payment_reference", "amount", "status"}


def parse_settlement_csv(content: str) -> list[dict]:
    reader = csv.DictReader(StringIO(content))
    if not reader.fieldnames or not REQUIRED_COLUMNS.issubset(set(reader.fieldnames)):
        missing = sorted(REQUIRED_COLUMNS - set(reader.fieldnames or []))
        raise ValueError(f"Invalid settlement file; missing columns: {', '.join(missing)}")
    rows = []
    seen = Counter()
    for row_number, row in enumerate(reader, start=2):
        reference = (row.get("payment_reference") or "").strip()
        status = (row.get("status") or "").strip()
        if not reference or not status:
            raise ValueError(f"Malformed settlement row {row_number}: reference and status are required")
        try:
            amount = Decimal((row.get("amount") or "").strip())
        except (InvalidOperation, AttributeError):
            raise ValueError(f"Malformed amount at row {row_number}") from None
        if not amount.is_finite() or amount < 0:
            raise ValueError(f"Invalid amount at row {row_number}")
        seen[reference] += 1
        rows.append({"payment_reference": reference, "amount": amount, "status": status, "row_number": row_number, "duplicate": seen[reference] > 1})
    return rows


def reconcile(settlement_rows: list[dict], paylink_records: dict[str, dict]) -> dict:
    """Compare biller rows to PayLink records keyed by payment reference."""
    matches, differences = [], []
    seen = set()
    for row in settlement_rows:
        ref = row["payment_reference"]
        if row.get("duplicate") or ref in seen:
            differences.append({"payment_reference": ref, "difference_type": "DUPLICATE_SETTLEMENT", "details": "Duplicate settlement row flagged; not counted as a match."})
            continue
        seen.add(ref)
        local = paylink_records.get(ref)
        if local is None:
            differences.append({"payment_reference": ref, "difference_type": "MISSING_IN_PAYLINK", "biller_amount": row["amount"], "details": "Biller settlement contains no matching PayLink payment."})
        elif Decimal(str(local["amount"])) != row["amount"]:
            differences.append({"payment_reference": ref, "difference_type": "AMOUNT_MISMATCH", "paylink_amount": Decimal(str(local["amount"])), "biller_amount": row["amount"], "details": "Settlement amount differs from PayLink amount."})
        elif str(local.get("status", "")).lower() != row["status"].lower():
            differences.append({"payment_reference": ref, "difference_type": "STATUS_MISMATCH", "paylink_amount": Decimal(str(local["amount"])), "biller_amount": row["amount"], "details": f"PayLink status is {local.get('status')}; biller status is {row['status']}."})
        else:
            matches.append(ref)
    for ref, local in paylink_records.items():
        if ref not in seen:
            differences.append({"payment_reference": ref, "difference_type": "MISSING_IN_BILLER", "paylink_amount": Decimal(str(local["amount"])), "details": "PayLink payment is absent from the settlement file."})
    return {"total_rows": len(settlement_rows), "matched_rows": len(matches), "difference_rows": len(differences), "matches": matches, "differences": differences}


def reconcile_with_details(settlement_rows: list[dict], paylink_records: dict[str, dict]) -> dict:
    """Strict wrapper used by the API; rejects ambiguous PayLink references."""
    if len(paylink_records) != len(set(paylink_records)):
        raise ValueError("PayLink payment references must be unique")
    for reference, record in paylink_records.items():
        if not reference or "amount" not in record or "status" not in record:
            raise ValueError("Each PayLink record requires reference, amount and status")
        amount = Decimal(str(record["amount"]))
        if not amount.is_finite() or amount < 0:
            raise ValueError(f"Invalid PayLink amount for {reference}")
    return reconcile(settlement_rows, paylink_records)
