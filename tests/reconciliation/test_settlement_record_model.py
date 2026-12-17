from decimal import Decimal
from uuid import uuid4

from src.models.settlement_record import SettlementRecord


def test_settlement_record_has_expected_table_and_columns():
    assert SettlementRecord.__tablename__ == "settlement_records"
    assert set(SettlementRecord.__table__.columns.keys()) == {
        "id",
        "settlement_file_id",
        "biller_reference",
        "amount",
        "status",
    }


def test_settlement_record_has_required_fields_and_decimal_amount():
    record = SettlementRecord(
        settlement_file_id=uuid4(),
        biller_reference="EC-123",
        amount=Decimal("100.00"),
        status="SETTLED",
    )

    assert record.amount == Decimal("100.00")
    assert record.status == "SETTLED"
    assert not SettlementRecord.__table__.c.settlement_file_id.nullable
    assert not SettlementRecord.__table__.c.biller_reference.nullable
    assert not SettlementRecord.__table__.c.amount.nullable
    assert not SettlementRecord.__table__.c.status.nullable


def test_settlement_record_points_to_settlement_files_and_allows_duplicates():
    foreign_keys = list(
        SettlementRecord.__table__.c.settlement_file_id.foreign_keys
    )

    assert len(foreign_keys) == 1
    assert str(foreign_keys[0].target_fullname) == "settlement_files.id"
    assert not SettlementRecord.__table__.c.biller_reference.unique
