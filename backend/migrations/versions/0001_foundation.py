"""Create DataGuard application metadata. Frozen Stage 1 revision."""
from alembic import op
from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Integer, JSON, String, Text, UniqueConstraint, func,
    Column,
)

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("email", String(320), nullable=False),
        Column("password_hash", String(255), nullable=False),
        Column("created_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        UniqueConstraint("email"),
    )

    op.create_table(
        "datasets",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("owner_id", String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        Column("name", String(160), nullable=False),
        Column("description", Text(), nullable=False),
        Column("source_type", String(32), nullable=False),
        Column("archived_at", DateTime(), nullable=True),
        Column("expected_interval_minutes", Integer(), nullable=True),
        Column("created_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        Column("updated_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        UniqueConstraint("owner_id", "name"),
        CheckConstraint("expected_interval_minutes IS NULL OR expected_interval_minutes > 0", name="positive_interval"),
    )

    op.create_table(
        "dataset_versions",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("dataset_id", String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False),
        Column("version_number", Integer(), nullable=False),
        Column("batch_id", String(36), nullable=False),
        Column("source_name", String(255), nullable=False),
        Column("volume_path", Text(), nullable=False),
        Column("file_format", String(16), nullable=False),
        Column("size_bytes", BigInteger(), nullable=False),
        Column("reader_options", JSON(), nullable=False),
        Column("created_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        UniqueConstraint("dataset_id", "version_number"),
        UniqueConstraint("batch_id"),
        UniqueConstraint("dataset_id", "id"),
        CheckConstraint("version_number > 0", name="positive_version"),
        CheckConstraint("size_bytes >= 0", name="nonnegative_size"),
        CheckConstraint("file_format IN ('csv', 'json', 'parquet')", name="supported_file_format"),
    )

    op.create_table(
        "validation_rules",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("dataset_id", String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False),
        Column("name", String(160), nullable=False),
        Column("description", Text(), nullable=False),
        Column("rule_type", String(40), nullable=False),
        Column("target_columns", JSON(), nullable=False),
        Column("parameters", JSON(), nullable=False),
        Column("severity", String(16), nullable=False),
        Column("enabled", Boolean(), nullable=False),
        Column("created_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        Column("updated_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        CheckConstraint("severity IN ('info', 'warning', 'error', 'critical')", name="rule_severity"),
    )
    op.create_index("ix_rules_dataset", "validation_rules", ["dataset_id"])

    op.create_table(
        "pipelines",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("dataset_id", String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False),
        Column("name", String(160), nullable=False),
        Column("job_id", BigInteger(), nullable=False),
        Column("schedule", JSON(), nullable=True),
        Column("created_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        Column("updated_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        UniqueConstraint("dataset_id", "name"),
        UniqueConstraint("dataset_id", "id"),
        CheckConstraint("job_id > 0", name="positive_job_id"),
    )

    op.create_table(
        "pipeline_runs",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("dataset_id", String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False),
        Column("version_id", String(36), nullable=False),
        Column("pipeline_id", String(36), nullable=False),
        Column("request_key", String(64), nullable=False),
        Column("remote_run_id", BigInteger(), nullable=True),
        Column("status", String(16), nullable=False),
        Column("manifest_path", Text(), nullable=False),
        Column("started_at", DateTime(), nullable=True),
        Column("ended_at", DateTime(), nullable=True),
        Column("error_message", Text(), nullable=True),
        Column("created_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        ForeignKeyConstraint(["dataset_id", "version_id"], ["dataset_versions.dataset_id", "dataset_versions.id"]),
        ForeignKeyConstraint(["dataset_id", "pipeline_id"], ["pipelines.dataset_id", "pipelines.id"]),
        UniqueConstraint("dataset_id", "request_key"),
        UniqueConstraint("remote_run_id"),
        CheckConstraint("status IN ('pending', 'queued', 'running', 'succeeded', 'failed', 'canceled', 'skipped')", name="run_status"),
    )
    op.create_index("ix_runs_pipeline", "pipeline_runs", ["pipeline_id", "created_at"])

    op.create_table(
        "pipeline_tasks",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("run_id", String(36), ForeignKey("pipeline_runs.id", ondelete="CASCADE"), nullable=False),
        Column("task_key", String(100), nullable=False),
        Column("attempt", Integer(), nullable=False),
        Column("status", String(16), nullable=False),
        Column("started_at", DateTime(), nullable=True),
        Column("ended_at", DateTime(), nullable=True),
        Column("error_message", Text(), nullable=True),
        UniqueConstraint("run_id", "task_key", "attempt"),
        CheckConstraint("attempt > 0", name="positive_attempt"),
        CheckConstraint("status IN ('pending', 'queued', 'running', 'succeeded', 'failed', 'canceled', 'skipped')", name="task_status"),
    )

    op.create_table(
        "remediation_events",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("source_run_id", String(36), ForeignKey("pipeline_runs.id", ondelete="RESTRICT"), nullable=False),
        Column("actor_id", String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        Column("record_id", String(128), nullable=False),
        Column("action", String(32), nullable=False),
        Column("payload_path", Text(), nullable=True),
        Column("revalidation_run_id", String(36), ForeignKey("pipeline_runs.id", ondelete="RESTRICT"), nullable=True),
        Column("created_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        CheckConstraint("action IN ('correct', 'resolve_duplicate', 'exclude')", name="remediation_action"),
    )
    op.create_index("ix_remediation_record", "remediation_events", ["source_run_id", "record_id"])

    op.create_table(
        "alert_configurations",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("dataset_id", String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False),
        Column("kind", String(40), nullable=False),
        Column("parameters", JSON(), nullable=False),
        Column("enabled", Boolean(), nullable=False),
        Column("updated_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        UniqueConstraint("dataset_id", "kind"),
    )

    op.create_table(
        "alerts",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("dataset_id", String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False),
        Column("event_key", String(128), nullable=False),
        Column("kind", String(40), nullable=False),
        Column("severity", String(16), nullable=False),
        Column("message", Text(), nullable=False),
        Column("acknowledged_at", DateTime(), nullable=True),
        Column("acknowledged_by", String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        Column("created_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        UniqueConstraint("dataset_id", "event_key"),
        CheckConstraint("severity IN ('info', 'warning', 'error', 'critical')", name="alert_severity"),
    )

    op.create_table(
        "application_settings",
        Column("id", String(36), primary_key=True, nullable=False),
        Column("user_id", String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        Column("key", String(80), nullable=False),
        Column("value", JSON(), nullable=False),
        Column("updated_at", DateTime(), nullable=False, server_default=func.current_timestamp()),
        UniqueConstraint("user_id", "key"),
    )


def downgrade() -> None:
    op.drop_table("application_settings")
    op.drop_table("alerts")
    op.drop_table("alert_configurations")
    op.drop_table("remediation_events")
    op.drop_table("pipeline_tasks")
    op.drop_table("pipeline_runs")
    op.drop_table("pipelines")
    op.drop_table("validation_rules")
    op.drop_table("dataset_versions")
    op.drop_table("datasets")
    op.drop_table("users")
