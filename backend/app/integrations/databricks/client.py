"""Server-side workspace and SQL adapters. Clients initialize only on remote calls."""
import hashlib
import json
import re
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from functools import cached_property
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from uuid import UUID

from databricks import sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config
from databricks.sdk.errors import BadRequest, NotFound, PermissionDenied, ResourceConflict, TooManyRequests, Unauthenticated
from fastapi import HTTPException

from app.integrations.databricks.contracts import RemoteError, RemoteErrorKind, RunStatus, TaskStatus


@contextmanager
def remote_call():
    try:
        yield
    except (RemoteError,HTTPException):
        raise
    except (PermissionDenied,Unauthenticated):
        raise RemoteError(RemoteErrorKind.AUTHORIZATION) from None
    except (BadRequest,NotFound):
        raise RemoteError(RemoteErrorKind.INVALID_REQUEST) from None
    except TooManyRequests:
        raise RemoteError(RemoteErrorKind.RATE_LIMITED) from None
    except Exception:
        raise RemoteError(RemoteErrorKind.UNAVAILABLE) from None


def digest(stream):
    result = hashlib.sha256()
    for chunk in iter(lambda:stream.read(1024*1024),b""):
        result.update(chunk)
    return result.hexdigest()


def state_of(state):
    life = getattr(getattr(state,"life_cycle_state",None),"value",None)
    result = getattr(getattr(state,"result_state",None),"value",None)
    if result:
        return {"SUCCESS":"succeeded","CANCELED":"canceled","EXCLUDED":"skipped"}.get(result,"failed")
    if life in {"SKIPPED","INTERNAL_ERROR","TERMINATED"}:
        return "skipped" if life=="SKIPPED" else "failed"
    return "running" if life in {"RUNNING","TERMINATING"} else "queued"


def timestamp(ms):
    return datetime.fromtimestamp(ms/1000,timezone.utc).replace(tzinfo=None) if ms else None


REPORTS = {"bronze":("bronze","records","record_id"),"silver":("silver",None,"record_id"),
    "quarantine":("quarantine","records","record_id"),"schema":("bronze","schema_snapshots","batch_id"),
    "profile":("gold","column_profiles","column_name"),"quality":("gold","dataset_quality","run_id"),
    "violations":("gold","rule_results","rule_id"),
    "schema_events":("gold","schema_events","column_path,event_id"),
    "drift":("gold","data_drift","column_name,metric"),
    "freshness_checks":("gold","freshness_checks","checked_at,check_id"),
    "task_metrics":("gold","pipeline_metrics","task_key,attempt"),
    "remediation_history":("quarantine","remediation_history","event_id")}


class Remote:
    def __init__(self,settings):
        self.settings = settings

    @cached_property
    def layout(self):
        names = ("catalog","volume","bronze_schema","silver_schema","gold_schema","quarantine_schema")
        layout = {k:getattr(self.settings,"databricks_"+k) for k in names}
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",v or "") for v in layout.values()):
            raise RemoteError(RemoteErrorKind.UNCONFIGURED)
        return layout

    @cached_property
    def config(self):
        s = self.settings
        if not s.databricks_host or urlsplit(s.databricks_host).scheme != "https":
            raise RemoteError(RemoteErrorKind.UNCONFIGURED)
        args = {"host":s.databricks_host,"http_timeout_seconds":30,"retry_timeout_seconds":30}
        if s.databricks_token:
            args.update(token=s.databricks_token.get_secret_value(),auth_type="pat")
        elif s.databricks_client_id and s.databricks_client_secret:
            args.update(client_id=s.databricks_client_id,client_secret=s.databricks_client_secret.get_secret_value(),auth_type="oauth-m2m")
        elif s.databricks_config_profile:
            args.update(profile=s.databricks_config_profile)
        else:
            raise RemoteError(RemoteErrorKind.UNCONFIGURED)
        return Config(**args)

    @cached_property
    def workspace(self):
        return WorkspaceClient(config=self.config)

    def root(self,dataset_id):
        return "/Volumes/{catalog}/{bronze_schema}/{volume}/datasets/".format(**self.layout)+str(UUID(dataset_id))

    def verify_access(self):
        with remote_call():
            self.workspace.current_user.me()
            self.workspace.volumes.read("{catalog}.{bronze_schema}.{volume}".format(**self.layout))
            self.query("SELECT 1 AS available",{})

    def upload(self,path,stream):
        with remote_call():
            self.workspace.files.create_directory(str(PurePosixPath(path).parent))
            stream.seek(0)
            try:
                self.workspace.files.upload(path,stream,overwrite=False)
            except ResourceConflict:
                stream.seek(0)
                with closing(self.workspace.files.download(path).contents) as existing:
                    if digest(existing)!=digest(stream):
                        raise HTTPException(409,"Immutable remote file differs from this request")

    def submit(self,job_id,manifest,path):
        params = {k:str(manifest[k]) for k in ("contract_version","dataset_id","version_id","run_id","batch_id")}
        with remote_call():
            waiter = self.workspace.jobs.run_now(job_id,idempotency_token=params["run_id"],
                job_parameters=dict(params,manifest_path=path,**self.layout))
            return waiter.response.run_id

    def status(self,remote_id):
        with remote_call():
            run = self.workspace.jobs.get_run(remote_id)
            tasks = tuple(TaskStatus(t.task_key,(t.attempt_number or 0)+1,state_of(t.state),
                                     timestamp(t.start_time),timestamp(t.end_time)) for t in run.tasks or [])
            return RunStatus(state_of(run.state),timestamp(run.start_time),timestamp(run.end_time),tasks)

    def cancel(self,remote_id):
        with remote_call():
            self.workspace.jobs.cancel_run(remote_id)

    def query(self,statement,params):
        with remote_call():
            if not self.settings.databricks_http_path:
                raise RemoteError(RemoteErrorKind.UNCONFIGURED)
            with sql.connect(server_hostname=urlsplit(self.config.host).hostname,
                             http_path=self.settings.databricks_http_path,
                             credentials_provider=lambda:self.config.authenticate,
                             _socket_timeout=30) as connection:
                with connection.cursor() as cursor:
                    cursor.execute(statement,params)
                    return [row.asDict() for row in cursor.fetchall()]

    def read(self,kind,version,run,offset,limit,*,record_id=None,severity=None,rule_id=None):
        layer,name,order = REPORTS[kind]
        name = name or "validated_"+UUID(version.dataset_id).hex
        table = f"{self.layout['catalog']}.{self.layout[layer+'_schema']}.{name}"
        params = dict(dataset_id=version.dataset_id,batch_id=version.batch_id,version_id=version.id)
        if kind=="remediation_history":
            params["revalidation_run_id"]=run.id
        elif kind not in {"bronze","schema"}:
            params["run_id"] = run.id
        if record_id:
            params["record_id"] = str(record_id)
        where = [f"{k} = :{k}" for k in params]
        if kind == "bronze":
            where.append("entry_kind = 'record'")
        if severity:
            params["severity"] = severity
            where.append("highest_severity = :severity")
        if rule_id:
            params["rule_id"] = str(rule_id)
            where.append("exists(failures, f -> f.rule_id = :rule_id)")
        # The connector returns nested complex types as JSON strings in some modes.
        params.update(limit=int(limit),offset=int(offset))
        rows = self.query(f"SELECT * FROM {table} WHERE {' AND '.join(where)} ORDER BY {order} LIMIT :limit OFFSET :offset",params)
        for row in rows:
            for key in ("values","notices","failures","remediation_event_ids","frequent_values","distribution"):
                if isinstance(row.get(key),str):
                    row[key] = json.loads(row[key])
        return rows
