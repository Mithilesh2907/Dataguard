"""Persist request identity before upload or submission, then reconcile by run UUID."""
import hashlib
import io
import json
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from app.api.context import dataset, public, utcnow
from app.services.monitoring import snapshot as monitoring_snapshot
from app.integrations.databricks.contracts import RemoteError, RemoteErrorKind, WorkspacePort
from app.models.metadata import (DatasetVersion, Pipeline, PipelineRun, PipelineTask,
                                Submission, ValidationRule)

TERMINAL = {"failed","canceled","skipped","succeeded"}


def uid():
    return str(uuid4())


def encoded(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()


def fingerprint(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def replay(db,owner,key,signature):
    existing = db.scalar(select(Submission).where(Submission.owner_id==owner.id,Submission.request_key==key))
    if existing and existing.fingerprint!=signature:
        raise HTTPException(409,"Request key already used with different input")
    return existing


def published(db,owner,dataset_id,version_id=None,run_id=None):
    dataset(db,owner,dataset_id)
    stmt = select(PipelineRun).where(PipelineRun.dataset_id==str(dataset_id),PipelineRun.status=="succeeded")
    if version_id:
        stmt = stmt.where(PipelineRun.version_id==str(version_id))
    if run_id:
        stmt = stmt.where(PipelineRun.id==str(run_id))
    run = db.scalar(stmt.order_by(PipelineRun.ended_at.desc(),PipelineRun.created_at.desc(),PipelineRun.id.desc()).limit(1))
    if not run:
        raise HTTPException(409,"No published run for this selection")
    return run


def reference(db,owner,rule):
    if rule["rule_type"]=="referential_integrity":
        p = rule["parameters"]
        run = published(db,owner,p["dataset_id"],run_id=p["run_id"])
        if db.get(DatasetVersion,run.version_id).batch_id!=p["batch_id"]:
            raise HTTPException(422,"Reference batch does not match published run")


def reserve(db,owner,remote,version,pipeline,key,signature,*,source=None,events=None):
    run_id = uid()
    root = remote.root(version.dataset_id)
    path = f"{root}/runs/{run_id}/manifest.json"
    run = PipelineRun(id=run_id,dataset_id=version.dataset_id,version_id=version.id,pipeline_id=pipeline.id,
                      request_key=key,manifest_path=path,status="pending")
    if source:
        snapshot = dict(source.manifest)
    else:
        rules = [public(r) for r in db.scalars(select(ValidationRule).where(
            ValidationRule.dataset_id==version.dataset_id,ValidationRule.enabled.is_(True)).order_by(ValidationRule.id))]
        for rule in rules:
            reference(db,owner,rule)
            for field in ("created_at","updated_at"):
                rule.pop(field)
        snapshot = dict(contract_version=1,dataset_id=version.dataset_id,version_id=version.id,
                        batch_id=version.batch_id,source_path=version.volume_path,source_name=version.source_name,
                        source_format=version.file_format,size_bytes=version.size_bytes,
                        reader_options=version.reader_options,rules=rules)
        prior = db.scalar(select(PipelineRun).where(PipelineRun.version_id==version.id,
            PipelineRun.status=="succeeded").order_by(PipelineRun.ended_at.desc(),PipelineRun.created_at.desc(),PipelineRun.id.desc()).limit(1))
        prior_submission = db.get(Submission,prior.id) if prior else None
        snapshot["remediation"] = prior_submission.manifest.get("remediation",[]) if prior_submission else []
    if "monitoring" not in snapshot:
        snapshot.update(monitoring_snapshot(db,version))
    snapshot["run_id"] = run_id
    if events:
        snapshot["remediation"] = [*snapshot.get("remediation",[]),*events]
    db.add(run)
    db.flush()
    sub = Submission(run_id=run_id,owner_id=owner.id,request_key=key,fingerprint=signature,manifest=snapshot)
    db.add(sub)
    return sub


def dispatch(db,remote: WorkspacePort,sub):
    run = db.get(PipelineRun,sub.run_id)
    if not run.remote_run_id and sub.ready and run.status=="pending":
        remote.upload(run.manifest_path,io.BytesIO(encoded(sub.manifest)))
        pipeline = db.get(Pipeline,run.pipeline_id)
        try:
            run.remote_run_id = remote.submit(pipeline.job_id,sub.manifest,run.manifest_path)
        except RemoteError as exc:
            if exc.kind in (RemoteErrorKind.INVALID_REQUEST,RemoteErrorKind.AUTHORIZATION):
                run.status = "failed"
                run.ended_at = utcnow()
                run.error_message = "Workspace rejected job submission"
                db.commit()
            raise
        run.status = "queued"
        db.commit()
    return dict(run_id=run.id,dataset_id=run.dataset_id,version_id=run.version_id,
                batch_id=sub.manifest["batch_id"],status=run.status)


def refresh(db,remote: WorkspacePort,run):
    if run.status in TERMINAL:
        return
    if not run.remote_run_id:
        sub = db.get(Submission,run.id)
        if sub and sub.ready:
            dispatch(db,remote,sub)
        else:
            return
    result = remote.status(run.remote_run_id)
    state = result.state
    run.status = state
    run.started_at = result.started_at
    run.ended_at = result.ended_at
    for task in result.tasks or []:
        attempt = task.attempt
        item = db.scalar(select(PipelineTask).where(PipelineTask.run_id==run.id,
            PipelineTask.task_key==task.task_key,PipelineTask.attempt==attempt))
        if not item:
            item = PipelineTask(run_id=run.id,task_key=task.task_key,attempt=attempt)
            db.add(item)
        item.status = task.state
        item.started_at,item.ended_at = task.started_at,task.ended_at
        item.error_message = "Lakeflow task failed" if item.status=="failed" else None
    run.error_message = "Lakeflow execution failed; inspect task statuses" if state=="failed" else None
    db.commit()
