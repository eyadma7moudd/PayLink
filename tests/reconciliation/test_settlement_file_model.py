from datetime import date
from uuid import uuid4

from src.models.settlement_file import SettlementFile


def test_settlement_file_has_expected_table_and_columns():
    assert SettlementFile.__tablename__ == "settlement_files"
    assert set(SettlementFile.__table__.columns.keys()) == {
        "id",
        "biller_id",
        "file_date",
        "file_name",
    }


def test_settlement_file_columns_have_expected_nullability_and_types():
    table = SettlementFile.__table__

    assert table.c.id.primary_key
    assert not table.c.biller_id.nullable
    assert not table.c.file_date.nullable
    assert not table.c.file_name.nullable
    assert isinstance(
        SettlementFile(
            biller_id=uuid4(),
            file_date=date.today(),
            file_name="daily.csv",
        ),
        SettlementFile,
    )


def test_settlement_file_points_to_billers():
    foreign_keys = list(SettlementFile.__table__.c.biller_id.foreign_keys)

    assert len(foreign_keys) == 1
    assert str(foreign_keys[0].target_fullname) == "billers.id"
