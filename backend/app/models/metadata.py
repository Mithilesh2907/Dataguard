"""Local application metadata. All timestamp columns use UTC."""
from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Integer, JSON, String, Text, UniqueConstraint, func,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def new_id() -> str:
    return str(uuid4())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    email: Mapped[str] = mapped_column(
        String(320), nullable=False
    )
    password_hash: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp()
    )

    datasets: Mapped[list["Dataset"]] = relationship(back_populates="owner", passive_deletes="all")


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (
        UniqueConstraint("owner_id", "name"),
        CheckConstraint("expected_interval_minutes IS NULL OR expected_interval_minutes > 0", name="positive_interval"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(
        String(160), nullable=False
    )
    description: Mapped[str] = mapped_column(
        Text(), nullable=False, default=""
    )
    source_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="file"
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(), nullable=True
    )
    expected_interval_minutes: Mapped[int | None] = mapped_column(
        Integer(), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp()
    )

    owner: Mapped[User] = relationship(back_populates="datasets")


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"
    __table_args__ = (
        UniqueConstraint("dataset_id", "version_number"),
        UniqueConstraint("batch_id"),
        UniqueConstraint("dataset_id", "id"),
        CheckConstraint("version_number > 0", name="positive_version"),
        CheckConstraint("size_bytes >= 0", name="nonnegative_size"),
        CheckConstraint("file_format IN ('csv', 'json', 'parquet')", name="supported_file_format"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(
        Integer(), nullable=False
    )
    batch_id: Mapped[str] = mapped_column(
        String(36), nullable=False
    )
    source_name: Mapped[str] = mapped_column(
        String(255), nullable=False
    )
    volume_path: Mapped[str] = mapped_column(
        Text(), nullable=False
    )
    file_format: Mapped[str] = mapped_column(
        String(16), nullable=False
    )
    size_bytes: Mapped[int] = mapped_column(
        BigInteger(), nullable=False
    )
    reader_options: Mapped[dict] = mapped_column(
        JSON(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp()
    )


class ValidationRule(Base):
    __tablename__ = "validation_rules"
    __table_args__ = (
        Index("ix_rules_dataset", "dataset_id"),
        CheckConstraint("severity IN ('info', 'warning', 'error', 'critical')", name="rule_severity"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(
        String(160), nullable=False
    )
    description: Mapped[str] = mapped_column(
        Text(), nullable=False, default=""
    )
    rule_type: Mapped[str] = mapped_column(
        String(40), nullable=False
    )
    target_columns: Mapped[list[str]] = mapped_column(
        JSON(), nullable=False
    )
    parameters: Mapped[dict] = mapped_column(
        JSON(), nullable=False, default=dict
    )
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean(), nullable=False, default=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp()
    )


class Pipeline(Base):
    __tablename__ = "pipelines"
    __table_args__ = (
        UniqueConstraint("dataset_id", "name"),
        UniqueConstraint("dataset_id", "id"),
        CheckConstraint("job_id > 0", name="positive_job_id"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(
        String(160), nullable=False
    )
    job_id: Mapped[int] = mapped_column(
        BigInteger(), nullable=False
    )
    schedule: Mapped[dict | None] = mapped_column(
        JSON(), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp()
    )


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"
    __table_args__ = (
        ForeignKeyConstraint(["dataset_id", "version_id"], ["dataset_versions.dataset_id", "dataset_versions.id"]),
        ForeignKeyConstraint(["dataset_id", "pipeline_id"], ["pipelines.dataset_id", "pipelines.id"]),
        UniqueConstraint("dataset_id", "request_key"),
        UniqueConstraint("remote_run_id"),
        Index("ix_runs_pipeline", "pipeline_id", "created_at"),
        CheckConstraint("status IN ('pending', 'queued', 'running', 'succeeded', 'failed', 'canceled', 'skipped')", name="run_status"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    version_id: Mapped[str] = mapped_column(
        String(36), nullable=False
    )
    pipeline_id: Mapped[str] = mapped_column(
        String(36), nullable=False
    )
    request_key: Mapped[str] = mapped_column(
        String(64), nullable=False
    )
    remote_run_id: Mapped[int | None] = mapped_column(
        BigInteger(), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending"
    )
    manifest_path: Mapped[str] = mapped_column(
        Text(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(
        Text(), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp()
    )


class PipelineTask(Base):
    __tablename__ = "pipeline_tasks"
    __table_args__ = (
        UniqueConstraint("run_id", "task_key", "attempt"),
        CheckConstraint("attempt > 0", name="positive_attempt"),
        CheckConstraint("status IN ('pending', 'queued', 'running', 'succeeded', 'failed', 'canceled', 'skipped')", name="task_status"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("pipeline_runs.id", ondelete="CASCADE"), nullable=False
    )
    task_key: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    attempt: Mapped[int] = mapped_column(
        Integer(), nullable=False, default=1
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(
        Text(), nullable=True
    )


class RemediationEvent(Base):
    __tablename__ = "remediation_events"
    __table_args__ = (
        Index("ix_remediation_record", "source_run_id", "record_id"),
        CheckConstraint("action IN ('correct', 'resolve_duplicate', 'exclude')", name="remediation_action"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    source_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("pipeline_runs.id", ondelete="RESTRICT"), nullable=False
    )
    actor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    record_id: Mapped[str] = mapped_column(
        String(128), nullable=False
    )
    action: Mapped[str] = mapped_column(
        String(32), nullable=False
    )
    payload_path: Mapped[str | None] = mapped_column(
        Text(), nullable=True
    )
    revalidation_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("pipeline_runs.id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp()
    )


class AlertConfiguration(Base):
    __tablename__ = "alert_configurations"
    __table_args__ = (
        UniqueConstraint("dataset_id", "kind"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    kind: Mapped[str] = mapped_column(
        String(40), nullable=False
    )
    parameters: Mapped[dict] = mapped_column(
        JSON(), nullable=False
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean(), nullable=False, default=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp()
    )


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        UniqueConstraint("dataset_id", "event_key"),
        CheckConstraint("severity IN ('info', 'warning', 'error', 'critical')", name="alert_severity"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False
    )
    event_key: Mapped[str] = mapped_column(
        String(128), nullable=False
    )
    kind: Mapped[str] = mapped_column(
        String(40), nullable=False
    )
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False
    )
    message: Mapped[str] = mapped_column(
        Text(), nullable=False
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(), nullable=True
    )
    acknowledged_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp()
    )


class ObservationReceipt(Base):
    __tablename__ = "observation_receipts"
    run_id: Mapped[str] = mapped_column(ForeignKey("pipeline_runs.id"), primary_key=True)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime())


class LoginSession(Base):
    __tablename__ = "login_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime())


class Submission(Base):
    """Immutable request identity and rule snapshot for replay after a network failure."""
    __tablename__ = "submissions"
    __table_args__ = (UniqueConstraint("owner_id", "request_key"),)
    run_id: Mapped[str] = mapped_column(ForeignKey("pipeline_runs.id"), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    request_key: Mapped[str] = mapped_column(String(64))
    fingerprint: Mapped[str] = mapped_column(String(64))
    manifest: Mapped[dict] = mapped_column(JSON())
    ready: Mapped[bool] = mapped_column(Boolean(), default=False)


class ApplicationSetting(Base):
    __tablename__ = "application_settings"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, nullable=False, default=new_id
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(
        String(80), nullable=False
    )
    value: Mapped[dict] = mapped_column(
        JSON(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(), nullable=False, server_default=func.current_timestamp(), onupdate=func.current_timestamp()
    )
