from datetime import datetime, timedelta, timezone
from typing import Literal
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from app.api.context import utcnow
from app.integrations.databricks.contracts import RemoteError, RemoteErrorKind
from app.models.metadata import (Alert, AlertConfiguration, Dataset, DatasetVersion, ObservationReceipt,
                                PipelineRun, Submission, new_id)
from app.schemas.requests import Input

KINDS = ("pipeline_failure","critical_validation","low_quality","schema_change","data_drift","stale")
Kind = Literal["pipeline_failure","critical_validation","low_quality","schema_change","data_drift","stale"]


class DriftPolicy(Input):
    relative_change: float = Field(0.25,ge=0,le=100,allow_inf_nan=False)
    percentage_points: float = Field(10,ge=0,le=100,allow_inf_nan=False)
    psi: float = Field(0.25,ge=0,le=100,allow_inf_nan=False)
    min_sample: int = Field(30,ge=1,le=1000000)


class Policy(Input):
    interval_minutes: int | None = Field(None,ge=1,le=525600)
    quality_floor: float = Field(90,ge=0,le=100,allow_inf_nan=False)
    drift: DriftPolicy = Field(default_factory=DriftPolicy)
    enabled_kinds: set[Kind] = Field(default_factory=lambda:set(KINDS))


def configuration(db,obj):
    entry=db.scalar(select(AlertConfiguration).where(AlertConfiguration.dataset_id==obj.id,
                                                      AlertConfiguration.kind=="monitoring"))
    values=dict(entry.parameters) if entry else {}
    return Policy(**dict(values,interval_minutes=obj.expected_interval_minutes))


def snapshot(db,version):
    obj=db.get(Dataset,version.dataset_id)
    pair=db.execute(select(PipelineRun,DatasetVersion).join(DatasetVersion,DatasetVersion.id==PipelineRun.version_id)
        .where(DatasetVersion.dataset_id==obj.id,DatasetVersion.version_number<version.version_number,
               PipelineRun.status=="succeeded").order_by(DatasetVersion.version_number.desc(),
               PipelineRun.ended_at.desc(),PipelineRun.id.desc()).limit(1)).first()
    baseline=None
    if pair:
        run,prior=pair
        baseline=dict(version_id=prior.id,batch_id=prior.batch_id,run_id=run.id)
    return {"monitoring":configuration(db,obj).model_dump(mode="json"),"baseline":baseline}


def notify(db,dataset_id,identity,kind,severity,message,policy):
    if kind not in policy.enabled_kinds:
        return
    stmt=insert(Alert).values(id=new_id(),dataset_id=dataset_id,event_key=f"{kind}/{identity}",
                              kind=kind,severity=severity,message=message)
    db.execute(stmt.on_conflict_do_nothing(index_elements=["dataset_id","event_key"]))


def as_utc_naive(value):
    if isinstance(value,str):
        value=datetime.fromisoformat(value.replace("Z","+00:00"))
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


def capture(db,remote,run):
    """Commit notifications and their receipt together. A warehouse outage remains replayable."""
    if db.get(ObservationReceipt,run.id):
        return
    sub=db.get(Submission,run.id)
    policy=Policy(**sub.manifest["monitoring"]) if sub and "monitoring" in sub.manifest else configuration(db,db.get(Dataset,run.dataset_id))
    if run.status=="failed":
        notify(db,run.dataset_id,run.id,"pipeline_failure","error","Pipeline failed: "+run.id,policy)
        db.commit()
    ingested=None
    if run.status in {"failed","succeeded"} and run.remote_run_id:
        gold="{catalog}.{gold_schema}".format(**remote.layout)
        # Every subquery is scoped to the same owner-resolved run and dataset.
        where="dataset_id=:dataset AND run_id=:run"
        signals=[f"(SELECT count(*) FROM {gold}.schema_events WHERE {where}) AS schema_count"]
        if run.status=="succeeded":
            signals.extend([
                f"(SELECT quality_score FROM {gold}.dataset_quality WHERE {where}) AS score",
                f"(SELECT ingested_at FROM {gold}.dataset_quality WHERE {where}) AS ingested",
                f"(SELECT sum(failed_records) FROM {gold}.rule_results WHERE {where} AND severity='critical') AS critical_count",
                f"(SELECT count(*) FROM {gold}.data_drift WHERE {where} AND outcome='drift') AS drift_count"])
        row=remote.query("SELECT "+", ".join(signals),{"dataset":run.dataset_id,"run":run.id})[0]
        if row["schema_count"]:
            notify(db,run.dataset_id,run.id,"schema_change","warning",f"{row['schema_count']} schema changes in run {run.id}",policy)
        if run.status=="succeeded":
            if row["ingested"] is None:
                raise RemoteError(RemoteErrorKind.UNAVAILABLE)
            ingested=as_utc_naive(row["ingested"])
            if row["score"] is not None and row["score"]<policy.quality_floor:
                notify(db,run.dataset_id,run.id,"low_quality","warning",f"Quality {row['score']:.1f}% in run {run.id}",policy)
            if row["critical_count"]:
                notify(db,run.dataset_id,run.id,"critical_validation","critical",f"Critical validation failures in run {run.id}",policy)
            if row["drift_count"]:
                notify(db,run.dataset_id,run.id,"data_drift","warning",f"{row['drift_count']} drift thresholds exceeded in run {run.id}",policy)
    db.add(ObservationReceipt(run_id=run.id,ingested_at=ingested))
    db.commit()


def freshness_state(last,interval,now):
    due=last+timedelta(minutes=interval) if last and interval else None
    status="unconfigured" if not interval else "unknown" if due is None else "stale" if now>due else "fresh"
    return dict(status=status,interval_minutes=interval,last_successful_ingestion=last,next_expected_at=due,checked_at=now)


def live_freshness(db,obj,remote=None):
    # A later validation of an old version cannot restart the freshness clock.
    run=db.scalar(select(PipelineRun).join(DatasetVersion,DatasetVersion.id==PipelineRun.version_id)
        .where(PipelineRun.dataset_id==obj.id,PipelineRun.status=="succeeded").order_by(
        DatasetVersion.version_number.desc(),PipelineRun.ended_at.desc(),PipelineRun.id.desc()).limit(1))
    receipt=db.get(ObservationReceipt,run.id) if run else None
    if run and not receipt and remote:
        capture(db,remote,run)
        receipt=db.get(ObservationReceipt,run.id)
    state=freshness_state(receipt.ingested_at if receipt else None,obj.expected_interval_minutes,utcnow())
    if state["status"]=="stale":
        key=run.version_id+"/"+str(obj.expected_interval_minutes)
        notify(db,obj.id,key,"stale","warning","Dataset update overdue since "+state["next_expected_at"].isoformat()+"Z",configuration(db,obj))
    db.commit()
    for key in ("last_successful_ingestion","next_expected_at","checked_at"):
        if state[key] is not None:
            state[key]=state[key].replace(tzinfo=timezone.utc)
    return dict(state,dataset_id=obj.id,run_id=run.id if run else None)


def reconcile(db,remote,owner_id=None,limit=10):
    stmt=select(PipelineRun).join(Dataset).outerjoin(ObservationReceipt,ObservationReceipt.run_id==PipelineRun.id).where(
        ObservationReceipt.run_id.is_(None),PipelineRun.status.in_(["succeeded","failed","skipped","canceled"]))
    active=select(Dataset).where(Dataset.archived_at.is_(None),Dataset.expected_interval_minutes.is_not(None))
    if owner_id:
        stmt=stmt.where(Dataset.owner_id==owner_id)
        active=active.where(Dataset.owner_id==owner_id)
    runs=db.scalars(stmt.order_by(PipelineRun.created_at,PipelineRun.id).limit(limit)).all()
    failure=None
    for run in runs:
        try:
            capture(db,remote,run)
        except RemoteError as exc:
            db.rollback()
            failure=exc
    for obj in db.scalars(active):
        live_freshness(db,obj)
    if failure:
        raise failure
    return len(runs)
