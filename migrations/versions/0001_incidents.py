"""Primera tabla incidents; no incorpora usuarios ni comentarios."""
from alembic import op
import sqlalchemy as sa

revision = "0001_incidents"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "incidents",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(10), nullable=False, server_default=sa.text("'medium'")),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'open'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high', 'critical')", name="ck_incidents_priority"),
        sa.CheckConstraint("status IN ('open', 'in_progress', 'resolved', 'closed')", name="ck_incidents_status"),
        sa.CheckConstraint("updated_at >= created_at", name="ck_incidents_dates"),
        schema="public",
    )


def downgrade():
    # Destructivo: no ejecutar contra la base compartida de desarrollo.
    op.drop_table("incidents", schema="public")
