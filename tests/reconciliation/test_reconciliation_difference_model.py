from uuid import uuid4

from src.models.reconciliation_difference import ReconciliationDifference


def test_reconciliation_difference_has_expected_table_and_columns():
    assert ReconciliationDifference.__tablename__ == (
        "reconciliation_differences"
    )
    assert set(ReconciliationDifference.__table__.columns.keys()) == {
        "id",
        "report_id",
        "payment_id",
        "settlement_record_id",
        "type",
        "note",
        "reviewed",
    }


def test_reconciliation_difference_allows_nullable_side_references():
    difference = ReconciliationDifference(
        report_id=uuid4(),
        payment_id=None,
        settlement_record_id=uuid4(),
        difference_type="UNEXPECTED_SETTLEMENT",
        note="No matching PayLink payment",
    )

    assert difference.payment_id is None
    assert difference.reviewed is None
    assert ReconciliationDifference.__table__.c.report_id.nullable is False
    assert ReconciliationDifference.__table__.c.payment_id.nullable
    assert ReconciliationDifference.__table__.c.settlement_record_id.nullable
    assert ReconciliationDifference.__table__.c.type.nullable is False
    assert ReconciliationDifference.__table__.c.note.nullable
    assert ReconciliationDifference.__table__.c.reviewed.nullable is False
    assert ReconciliationDifference.__table__.c.reviewed.default.arg is False


def test_reconciliation_difference_points_to_report_payment_and_record():
    expected_targets = {
        "report_id": "reconciliation_reports.id",
        "payment_id": "payments.id",
        "settlement_record_id": "settlement_records.id",
    }

    for column_name, target in expected_targets.items():
        foreign_keys = list(
            getattr(ReconciliationDifference.__table__.c, column_name).foreign_keys
        )
        assert len(foreign_keys) == 1
        assert str(foreign_keys[0].target_fullname) == target
