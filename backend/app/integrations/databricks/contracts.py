"""Typed workspace/warehouse boundary and public-safe failure categories."""
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import BinaryIO, Literal, Protocol

from app.models.metadata import DatasetVersion, PipelineRun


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


RunState = Literal["pending","queued","running","succeeded","failed","canceled","skipped"]


@dataclass(frozen=True)
class TaskStatus:
    task_key: str
    attempt: int
    state: RunState
    started_at: datetime | None
    ended_at: datetime | None


@dataclass(frozen=True)
class RunStatus:
    state: RunState
    started_at: datetime | None
    ended_at: datetime | None
    tasks: tuple[TaskStatus,...]


class WorkspacePort(Protocol):
    def verify_access(self) -> None: ...
    def root(self,dataset_id: str) -> str: ...
    def upload(self,path: str,stream: BinaryIO) -> None: ...
    def submit(self,job_id: int,manifest: dict,path: str) -> int: ...
    def status(self,remote_id: int) -> RunStatus: ...
    def cancel(self,remote_id: int) -> None: ...


class AnalyticsPort(Protocol):
    def read(self,kind: str,version: DatasetVersion,run: PipelineRun,offset: int,limit: int,
             *,record_id=None,severity=None,rule_id=None) -> list[dict]: ...
