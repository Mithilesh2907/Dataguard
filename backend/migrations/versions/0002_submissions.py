"""Persist expiring sessions and replayable run reservations."""
from alembic import op
import sqlalchemy as sa

revision = "0002_submissions"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("login_sessions",
        sa.Column("digest",sa.String(64),primary_key=True),
        sa.Column("user_id",sa.String(36),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),
        sa.Column("expires_at",sa.DateTime(),nullable=False))
    op.create_table("submissions",
        sa.Column("run_id",sa.String(36),sa.ForeignKey("pipeline_runs.id"),primary_key=True),
        sa.Column("owner_id",sa.String(36),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("request_key",sa.String(64),nullable=False),
        sa.Column("fingerprint",sa.String(64),nullable=False),
        sa.Column("manifest",sa.JSON(),nullable=False),
        sa.Column("ready",sa.Boolean(),nullable=False),
        sa.UniqueConstraint("owner_id","request_key"))


def downgrade():
    op.drop_table("submissions")
    op.drop_table("login_sessions")
