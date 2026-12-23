"""Record the Layer 1 prompt version of each AI test-set round.

Revision ID: 20261223_02
Revises: 20261223_01

One additive nullable column only. A round that was produced by an earlier prompt
wording keeps its empty value, so a comparison across prompt versions stays honest
and no operational table is altered.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261223_02"
down_revision = "20261223_01"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "ai_test_set_runs" not in tables:
        return
    columns = {c["name"] for c in sa.inspect(bind).get_columns("ai_test_set_runs")}
    if "prompt_version" not in columns:
        op.add_column("ai_test_set_runs",
                      sa.Column("prompt_version", sa.String(64), nullable=False,
                                server_default=""))


def downgrade():
    pass
