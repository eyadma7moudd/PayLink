"""Create Member 4 notification, audit and reconciliation tables."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261211_01"
down_revision = None
branch_labels = ("member4",)
depends_on = None


def upgrade():
    op.create_table("message_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("code", "channel", name="uq_message_template_code_channel"))
    op.create_table("notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("payment_reference", sa.String(80), nullable=False),
        sa.Column("recipient", sa.String(255), nullable=False),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("template_code", sa.String(80), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(20), nullable=False, server_default="Pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("attempts >= 0", name="ck_notifications_attempts_nonnegative"),
        sa.UniqueConstraint("payment_reference", "channel", name="uq_notification_payment_channel"))
    op.create_index("ix_notifications_payment_reference", "notifications", ["payment_reference"])
    op.create_index("ix_notifications_status", "notifications", ["status"])
    op.create_table("settlement_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("biller_code", sa.String(80), nullable=False),
        sa.Column("business_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="Uploaded"),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_table("settlement_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("settlement_file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("settlement_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_reference", sa.String(80), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("biller_status", sa.String(30), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False))
    op.create_index("ix_settlement_records_payment_reference", "settlement_records", ["payment_reference"])
    op.create_table("reconciliation_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("settlement_file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("settlement_files.id"), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("matched_rows", sa.Integer(), nullable=False),
        sa.Column("difference_rows", sa.Integer(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_table("reconciliation_differences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("report_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("reconciliation_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payment_reference", sa.String(80), nullable=False),
        sa.Column("difference_type", sa.String(40), nullable=False),
        sa.Column("paylink_amount", sa.Numeric(12, 2)),
        sa.Column("biller_amount", sa.Numeric(12, 2)),
        sa.Column("details", sa.Text(), nullable=False))
    op.create_table("audit_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("actor_id", sa.String(80), nullable=False),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity_type", sa.String(80), nullable=False),
        sa.Column("entity_reference", sa.String(100), nullable=False),
        sa.Column("outcome", sa.String(30), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_index("ix_audit_log_created_at", "audit_log", ["created_at"])
    op.create_table("config_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("key", sa.String(100), nullable=False, unique=True),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column("updated_by", sa.String(80), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))


def downgrade():
    op.drop_table("config_settings")
    op.drop_index("ix_audit_log_created_at", table_name="audit_log")
    op.drop_table("audit_log")
    op.drop_table("reconciliation_differences")
    op.drop_table("reconciliation_reports")
    op.drop_index("ix_settlement_records_payment_reference", table_name="settlement_records")
    op.drop_table("settlement_records")
    op.drop_table("settlement_files")
    op.drop_index("ix_notifications_status", table_name="notifications")
    op.drop_index("ix_notifications_payment_reference", table_name="notifications")
    op.drop_table("notifications")
    op.drop_table("message_templates")
