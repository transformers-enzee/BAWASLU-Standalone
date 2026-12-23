"""BAWASLU_AI_TEST_SET_V1 developer testing records.

Revision ID: 20261223_01
Revises: 20261126_01

Two additive tables only: a developer-confirmed expectation per test post and one
row per developer-triggered Phase 1 test run. No operational table is altered.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261223_01"
down_revision = "20261126_01"
branch_labels = None
depends_on = None


def upgrade():
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "ai_test_set_expectations" not in tables:
        op.create_table(
            "ai_test_set_expectations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("dataset_id", sa.String(64), nullable=False),
            sa.Column("test_key", sa.String(16), nullable=False),
            sa.Column("expected_json", sa.Text(), nullable=False),
            sa.Column("status", sa.String(24), nullable=False),
            sa.Column("note", sa.Text(), nullable=False),
            sa.Column("confirmed_by", sa.String(128), nullable=False),
            sa.Column("confirmed_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"),
                      nullable=False),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"),
                      nullable=False),
            sa.UniqueConstraint("dataset_id", "test_key", name="uq_ai_test_set_expectation"))
        op.create_index("ix_ai_test_set_expectations_dataset", "ai_test_set_expectations",
                        ["dataset_id"])
    if "ai_test_set_runs" not in tables:
        op.create_table(
            "ai_test_set_runs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("dataset_id", sa.String(64), nullable=False),
            sa.Column("run_version", sa.Integer(), nullable=False),
            sa.Column("contract", sa.String(64), nullable=False),
            sa.Column("model", sa.String(100), nullable=False),
            sa.Column("status", sa.String(32), nullable=False),
            sa.Column("requests_used", sa.Integer(), nullable=False),
            sa.Column("cache_hits", sa.Integer(), nullable=False),
            sa.Column("usage_json", sa.Text(), nullable=False),
            sa.Column("results_json", sa.Text(), nullable=False),
            sa.Column("comparison_json", sa.Text(), nullable=False),
            sa.Column("report_json", sa.Text(), nullable=False),
            sa.Column("actor_id", sa.String(128), nullable=False),
            sa.Column("actor_name", sa.String(255), nullable=False),
            sa.Column("started_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"),
                      nullable=False),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("dataset_id", "run_version", name="uq_ai_test_set_run_version"))
        op.create_index("ix_ai_test_set_runs_dataset", "ai_test_set_runs", ["dataset_id"])
    if op.get_bind().dialect.name == "postgresql":
        for name in ("ai_test_set_expectations", "ai_test_set_runs"):
            op.execute("ALTER TABLE " + name + " ENABLE ROW LEVEL SECURITY")
            op.execute("REVOKE ALL ON TABLE " + name + " FROM PUBLIC, anon, authenticated")
            op.execute("REVOKE ALL ON SEQUENCE " + name + "_id_seq FROM PUBLIC, anon, authenticated")


def downgrade():
    pass
