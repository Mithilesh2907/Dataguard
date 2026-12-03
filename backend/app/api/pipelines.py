from uuid import UUID
from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from sqlalchemy import select

from app.api.context import DB, Owner, Limit, Offset, dataset, list_page, owned, public
from app.api.datasets import Key
from app.models.metadata import Dataset, DatasetVersion, Pipeline, PipelineRun, PipelineTask, Submission
from app.schemas.requests import Input, Name, PipelineInput, RunInput
from app.services.execution import TERMINAL, dispatch, fingerprint, refresh, replay, reserve

router = APIRouter(tags=["execution"])
TASKS = ["ingest","schema_check","profile","evaluate","split","gold","drift","freshness"]


class PipelineEdit(Input):
    name: Name | None = None
    interval_minutes: int | None = Field(None,ge=1,le=525600)


@router.get("/pipelines")
def pipelines(db: DB,owner: Owner,dataset_id: UUID | None=None,offset: Offset=0,limit: Limit=50):
    stmt = select(Pipeline).join(Dataset).where(Dataset.owner_id==owner.id)
    if dataset_id:
        stmt = stmt.where(Pipeline.dataset_id==str(dataset_id))
    return list_page(db,stmt.order_by(Pipeline.created_at,Pipeline.id),offset,limit)


@router.post("/pipelines",status_code=201)
def create(body: PipelineInput,request: Request,db: DB,owner: Owner):
    obj = dataset(db,owner,body.dataset_id,True)
    job = request.app.state.settings.databricks_job_id
    if not job:
        raise HTTPException(503,"Configure the Lakeflow job")
    pipeline = Pipeline(dataset_id=obj.id,name=body.name,job_id=job)
    db.add(pipeline)
    db.commit()
    return public(pipeline)


@router.get("/pipelines/{id}")
def get_pipeline(id: UUID,db: DB,owner: Owner):
    return dict(public(owned(db,owner,Pipeline,id)),tasks=TASKS)


@router.patch("/pipelines/{id}")
def edit_pipeline(id: UUID,body: PipelineEdit,request: Request,db: DB,owner: Owner):
    obj = owned(db,owner,Pipeline,id,True)
    if body.name:
        obj.name = body.name
    if "interval_minutes" in body.model_fields_set:
        if body.interval_minutes and not request.app.state.settings.schedule_enabled:
            raise HTTPException(409,"Enable the backend schedule worker before configuring an interval")
        obj.schedule = {"interval_minutes":body.interval_minutes} if body.interval_minutes else None
    db.commit()
    return public(obj)


def submit_version(db,owner,remote,pipeline,version,key,signature,source=None):
    sub = replay(db,owner,key,signature)
    if not sub:
        active = db.scalar(select(PipelineRun.id).where(PipelineRun.version_id==version.id,
            PipelineRun.status.not_in(TERMINAL)).limit(1))
        if active:
            raise HTTPException(409,"Reconcile the active run for this version first")
        sub = reserve(db,owner,remote,version,pipeline,key,signature,source=source)
        sub.ready = True
        db.commit()
    return dispatch(db,remote,sub)


@router.post("/pipelines/{id}/run",status_code=202)
def run_pipeline(id: UUID,body: RunInput,key: Key,request: Request,db: DB,owner: Owner):
    with request.app.state.run_lock:
        pipeline = owned(db,owner,Pipeline,id,True)
        version = owned(db,owner,DatasetVersion,body.version_id)
        if version.dataset_id!=pipeline.dataset_id:
            raise HTTPException(422,"Version belongs to another dataset")
        return submit_version(db,owner,request.app.state.remote,pipeline,version,key,fingerprint(["run",pipeline.id,version.id]))


@router.get("/runs")
def runs(db: DB,owner: Owner,dataset_id: UUID | None=None,status: str | None=None,offset: Offset=0,limit: Limit=50):
    stmt = select(PipelineRun).join(Dataset).where(Dataset.owner_id==owner.id)
    if dataset_id:
        stmt = stmt.where(PipelineRun.dataset_id==str(dataset_id))
    if status:
        stmt = stmt.where(PipelineRun.status==status)
    return list_page(db,stmt.order_by(PipelineRun.created_at.desc(),PipelineRun.id.desc()),offset,limit)


@router.get("/runs/{id}")
def detail(id: UUID,request: Request,db: DB,owner: Owner):
    with request.app.state.run_lock:
        run = owned(db,owner,PipelineRun,id)
        refresh(db,request.app.state.remote,run)
        tasks = db.scalars(select(PipelineTask).where(PipelineTask.run_id==run.id)
                           .order_by(PipelineTask.task_key,PipelineTask.attempt)).all()
        duration = (run.ended_at-run.started_at).total_seconds() if run.started_at and run.ended_at else None
        host = request.app.state.settings.databricks_host
        job = db.get(Pipeline,run.pipeline_id)
        logs = f"{host.rstrip('/')}/jobs/{job.job_id}/runs/{run.remote_run_id}" if host and run.remote_run_id else None
        return dict(public(run),tasks=[public(t) for t in tasks],duration_seconds=duration,workspace_run_url=logs)


@router.post("/runs/{id}/retry",status_code=202)
def retry(id: UUID,key: Key,request: Request,db: DB,owner: Owner):
    with request.app.state.run_lock:
        run = owned(db,owner,PipelineRun,id,True)
        if run.status not in {"failed","canceled","skipped"}:
            raise HTTPException(409,"Retry requires an unsuccessful terminal run")
        signature = fingerprint(["retry",run.id])
        if not replay(db,owner,key,signature) and run.ended_at and db.scalar(select(PipelineRun.id).where(
            PipelineRun.version_id==run.version_id,PipelineRun.status=="succeeded",
            PipelineRun.ended_at>run.ended_at).limit(1)):
            raise HTTPException(409,"A newer publication exists; launch a new validation with the current snapshot")
        return submit_version(db,owner,request.app.state.remote,db.get(Pipeline,run.pipeline_id),
            db.get(DatasetVersion,run.version_id),key,signature,db.get(Submission,run.id))


@router.post("/runs/{id}/cancel",status_code=202)
def cancel(id: UUID,request: Request,db: DB,owner: Owner):
    with request.app.state.run_lock:
        run = owned(db,owner,PipelineRun,id)
        if run.status in TERMINAL:
            raise HTTPException(409,"Run is already terminal")
        if not run.remote_run_id:
            sub = db.get(Submission,run.id)
            if not sub.ready:
                raise HTTPException(409,"Replay the original upload to finish staging")
            dispatch(db,request.app.state.remote,sub)
        request.app.state.remote.cancel(run.remote_run_id)
        return dict(run_id=run.id,status=run.status,cancel_requested=True)
