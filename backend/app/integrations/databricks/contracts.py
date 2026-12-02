"""Boundaries for future remote adapters. Construction and imports perform no I/O."""
from dataclasses import dataclass
from enum import StrEnum
from typing import BinaryIO, Literal, Protocol
from uuid import UUID


class RemoteErrorKind(StrEnum):
    UNCONFIGURED = "unconfigured"
    AUTHORIZATION = "authorization"
    UNAVAILABLE = "unavailable"
    INVALID_REQUEST = "invalid_request"
    RATE_LIMITED = "rate_limited"


class RemoteError(Exception):
    """Safe category for API translation. Keep provider messages out of responses."""

    def __init__(self, kind: RemoteErrorKind):
        self.kind = kind
        super().__init__(kind.value)


@dataclass(frozen=True)
class BatchRef:
    dataset_id: UUID
    version_id: UUID
    batch_id: UUID


@dataclass(frozen=True)
class RunRequest:
    batch: BatchRef
    run_id: UUID
    manifest_path: str
    contract_version: Literal[1] = 1


RunState = Literal["pending", "queued", "running", "succeeded", "failed", "canceled", "skipped"]


@dataclass(frozen=True)
class TaskStatus:
    task_key: str
    attempt: int
    state: RunState


@dataclass(frozen=True)
class RunStatus:
    remote_run_id: int
    state: RunState
    tasks: tuple[TaskStatus, ...]


class WorkspacePort(Protocol):
    """Future backend adapter authenticates with one configured workspace identity."""

    def verify_access(self) -> None: ...
    def verify_volume(self, catalog: str, schema: str, volume: str) -> None: ...
    def upload(self, volume_path: str, content: BinaryIO) -> None: ...
    def submit(self, job_id: int, request: RunRequest) -> int: ...
    def status(self, remote_run_id: int) -> RunStatus: ...
    def cancel(self, remote_run_id: int) -> None: ...


Report = Literal[
    "bronze", "silver", "quarantine", "schema", "profile", "quality",
    "violations", "schema_drift", "data_drift", "freshness",
]


class AnalyticsPort(Protocol):
    """Read allowlisted reports with bounded, ordered pagination after authorization."""

    def read_page(
        self, report: Report, batch: BatchRef, run_id: UUID, *, offset: int, limit: int
    ) -> list[dict[str, object]]: ...
