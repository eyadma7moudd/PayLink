from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from src.payments.settlement_query import SettlementPaymentRecord
from src.reconciliation.comparison import compare_settlement_records
from src.reconciliation.contracts import (
    DifferenceType,
    SettlementRecordView,
    SettlementStatus,
)

NOW = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)


def settlement(reference="EC-1", amount="100.00", status=SettlementStatus.SETTLED):
    return SettlementRecordView(
        id=uuid4(),
        biller_reference=reference,
        amount=Decimal(amount),
        status=status,
    )


def payment(
    reference="EC-1",
    amount="100.00",
    state="Completed",
    biller_reference="EC-1",
):
    return SettlementPaymentRecord(
        payment_id=uuid4(),
        reference=reference,
        biller_reference=biller_reference,
        bill_amount=Decimal(amount),
        state=state,
        created_at=NOW,
    )


def types(differences):
    return [difference.difference_type for difference in differences]


def test_matching_settlement_and_completed_payment_has_no_difference():
    assert types(compare_settlement_records([settlement()], [payment()])) == []


def test_amount_mismatch_is_flagged_with_both_record_ids():
    settlement_record = settlement(amount="101.00")
    paylink_payment = payment()

    differences = compare_settlement_records([settlement_record], [paylink_payment])

    assert types(differences) == [DifferenceType.AMOUNT_MISMATCH]
    assert differences[0].payment_id == paylink_payment.payment_id
    assert differences[0].settlement_record_id == settlement_record.id


def test_settled_record_for_failed_payment_is_status_mismatch():
    differences = compare_settlement_records(
        [settlement()], [payment(state="Failed")]
    )

    assert types(differences) == [DifferenceType.STATUS_MISMATCH]


def test_settlement_without_payment_is_unexpected_settlement():
    settlement_record = settlement(reference="EC-MISSING")

    differences = compare_settlement_records([settlement_record], [])

    assert types(differences) == [DifferenceType.UNEXPECTED_SETTLEMENT]
    assert differences[0].settlement_record_id == settlement_record.id


def test_expected_payment_without_settlement_is_missing_settlement():
    paylink_payment = payment(reference="EC-MISSING")

    differences = compare_settlement_records([], [paylink_payment])

    assert types(differences) == [DifferenceType.MISSING_SETTLEMENT]
    assert differences[0].payment_id == paylink_payment.payment_id


def test_duplicate_settlement_reference_is_flagged_without_double_matching():
    first = settlement()
    duplicate = settlement()

    differences = compare_settlement_records(
        [first, duplicate], [payment()]
    )

    assert types(differences) == [DifferenceType.DUPLICATE_SETTLEMENT]
    assert differences[0].settlement_record_id == duplicate.id


def test_unknown_payment_without_settlement_is_flagged_for_investigation():
    differences = compare_settlement_records(
        [], [payment(reference="EC-UNKNOWN", state="Unknown")]
    )

    assert types(differences) == [DifferenceType.MISSING_SETTLEMENT]
