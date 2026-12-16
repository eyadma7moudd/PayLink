"""Pure settlement-to-PayLink comparison logic."""

from collections.abc import Sequence

from src.payments.settlement_query import SettlementPaymentRecord
from src.payments.states.base import PaymentStateName
from src.reconciliation.contracts import (
    DifferenceType,
    ReconciliationDifferenceInput,
    SettlementRecordView,
    SettlementStatus,
)

_SETTLEMENT_EXPECTED_PAYMENT_STATES = {
    PaymentStateName.COMPLETED.value,
    PaymentStateName.FAILED.value,
    PaymentStateName.REFUNDED.value,
    PaymentStateName.UNKNOWN.value,
}


def compare_settlement_records(
    settlement_records: Sequence[SettlementRecordView],
    payments: Sequence[SettlementPaymentRecord],
) -> list[ReconciliationDifferenceInput]:
    """Compare normalized settlement rows with PayLink payment snapshots.

    The function does not mutate either input and does not change payment
    states. It returns differences in deterministic input/reference order.
    """

    differences: list[ReconciliationDifferenceInput] = []
    settlement_by_reference: dict[str, list[SettlementRecordView]] = {}
    payment_by_reference: dict[str, SettlementPaymentRecord] = {}

    for record in settlement_records:
        settlement_by_reference.setdefault(record.biller_reference, []).append(
            record
        )

    for payment in payments:
        if payment.biller_reference is not None:
            payment_by_reference.setdefault(payment.biller_reference, payment)

    for record in settlement_records:
        records_for_reference = settlement_by_reference[record.biller_reference]
        if records_for_reference[0].id != record.id:
            differences.append(
                ReconciliationDifferenceInput(
                    difference_type=DifferenceType.DUPLICATE_SETTLEMENT,
                    settlement_record_id=record.id,
                    note=(
                        "Duplicate settlement reference: "
                        f"{record.biller_reference}"
                    ),
                )
            )
            continue

        payment = payment_by_reference.get(record.biller_reference)
        if payment is None:
            differences.append(
                ReconciliationDifferenceInput(
                    difference_type=DifferenceType.UNEXPECTED_SETTLEMENT,
                    settlement_record_id=record.id,
                    note=(
                        "No matching PayLink payment for biller reference "
                        f"{record.biller_reference}"
                    ),
                )
            )
            continue

        if record.amount != payment.bill_amount:
            differences.append(
                ReconciliationDifferenceInput(
                    difference_type=DifferenceType.AMOUNT_MISMATCH,
                    payment_id=payment.payment_id,
                    settlement_record_id=record.id,
                    note=(
                        f"Settlement amount {record.amount} does not match "
                        f"PayLink bill amount {payment.bill_amount}"
                    ),
                )
            )

        if not _status_matches(record.status, payment.state):
            differences.append(
                ReconciliationDifferenceInput(
                    difference_type=DifferenceType.STATUS_MISMATCH,
                    payment_id=payment.payment_id,
                    settlement_record_id=record.id,
                    note=(
                        f"Settlement status {record.status.value} does not "
                        f"match PayLink state {payment.state}"
                    ),
                )
            )

    settlement_references = set(settlement_by_reference)
    for payment in payments:
        if (
            payment.biller_reference not in settlement_references
            and payment.state in _SETTLEMENT_EXPECTED_PAYMENT_STATES
        ):
            differences.append(
                ReconciliationDifferenceInput(
                    difference_type=DifferenceType.MISSING_SETTLEMENT,
                    payment_id=payment.payment_id,
                    note=(
                        "No settlement record for PayLink payment "
                        f"{payment.reference}"
                    ),
                )
            )

    return differences


def _status_matches(
    settlement_status: SettlementStatus,
    payment_state: str,
) -> bool:
    if settlement_status is SettlementStatus.SETTLED:
        return payment_state == PaymentStateName.COMPLETED.value
    return payment_state in {
        PaymentStateName.FAILED.value,
        PaymentStateName.REFUNDED.value,
    }
