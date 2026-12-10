"""Add bounded URL linked collection run snapshots."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "o1p2q3r4s5t6"
down_revision = "n0p1q2r3s4t5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "linked_collection_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("root_source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("root_extraction_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("analysis_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("policy_version", sa.String(length=32), nullable=False),
        sa.Column("max_pages", sa.Integer(), nullable=False),
        sa.Column("max_depth", sa.Integer(), nullable=False),
        sa.Column("selected_sources_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("candidate_decisions_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("failures_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_run_id"], ["analysis_runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["root_extraction_run_id"], ["extraction_runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["root_source_id"], ["source_items.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_linked_collection_root_extraction", "linked_collection_runs", ["root_extraction_run_id"], unique=True)
    op.create_index("ix_linked_collection_root_source_created", "linked_collection_runs", ["root_source_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_linked_collection_root_source_created", table_name="linked_collection_runs")
    op.drop_index("uq_linked_collection_root_extraction", table_name="linked_collection_runs")
    op.drop_table("linked_collection_runs")
