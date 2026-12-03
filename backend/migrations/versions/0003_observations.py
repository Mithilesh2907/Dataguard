"""Checkpoint notification delivery and the successful ingestion timestamp."""
from alembic import op
import sqlalchemy as sa

revision = "0003_observations"
down_revision = "0002_submissions"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("observation_receipts",
        sa.Column("run_id",sa.String(36),sa.ForeignKey("pipeline_runs.id"),primary_key=True),
        sa.Column("ingested_at",sa.DateTime(),nullable=True))


def downgrade():
    op.drop_table("observation_receipts")
