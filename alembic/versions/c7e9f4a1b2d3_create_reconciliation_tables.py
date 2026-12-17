"""create reconciliation tables

Revision ID: c7e9f4a1b2d3
Revises: a6f946622480
Create Date: 2026-12-16

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c7e9f4a1b2d3"
down_revision: Union[str, Sequence[str], None] = "a6f946622480"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "settlement_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("biller_id", sa.Uuid(), nullable=False),
        sa.Column("file_date", sa.Date(), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.ForeignKeyConstraint(["biller_id"], ["billers.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_settlement_files_biller_file_date",
        "settlement_files",
        ["biller_id", "file_date"],
    )

    op.create_table(
        "settlement_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("settlement_file_id", sa.Uuid(), nullable=False),
        sa.Column("biller_reference", sa.String(length=100), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.ForeignKeyConstraint(
            ["settlement_file_id"], ["settlement_files.id"]
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_settlement_records_file_reference",
        "settlement_records",
        ["settlement_file_id", "biller_reference"],
    )

    op.create_table(
        "reconciliation_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("settlement_file_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(
            ["settlement_file_id"], ["settlement_files.id"]
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "reconciliation_differences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("report_id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=True),
        sa.Column("settlement_record_id", sa.Uuid(), nullable=True),
        sa.Column("type", sa.String(length=30), nullable=False),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column(
            "reviewed",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["report_id"], ["reconciliation_reports.id"]
        ),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"]),
        sa.ForeignKeyConstraint(
            ["settlement_record_id"], ["settlement_records.id"]
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_reconciliation_differences_report_reviewed",
        "reconciliation_differences",
        ["report_id", "reviewed"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_reconciliation_differences_report_reviewed",
        table_name="reconciliation_differences",
    )
    op.drop_table("reconciliation_differences")
    op.drop_table("reconciliation_reports")
    op.drop_index(
        "ix_settlement_records_file_reference",
        table_name="settlement_records",
    )
    op.drop_table("settlement_records")
    op.drop_index(
        "ix_settlement_files_biller_file_date",
        table_name="settlement_files",
    )
    op.drop_table("settlement_files")
