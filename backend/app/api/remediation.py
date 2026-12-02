import io
import json
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.api.context import DB, Owner, Limit, Offset, list_page, owned, utcnow
from app.api.datasets import Key
from app.models.metadata import DatasetVersion, Pipeline, PipelineRun, RemediationEvent, Submission
from app.schemas.requests import Correction
from app.services.execution import TERMINAL, dispatch, encoded, fingerprint, published, replay, reserve, uid

router = APIRouter(tags=["quarantine"])


@router.get("/remediation")
def history(source_run_id: UUID,db: DB,owner: Owner,offset: Offset=0,limit: Limit=50):
    run = owned(db,owner,PipelineRun,source_run_id)
    return list_page(db,select(RemediationEvent).where(RemediationEvent.source_run_id==run.id)
                     .order_by(RemediationEvent.created_at.desc(),RemediationEvent.id),offset,limit)


@router.post("/remediation",status_code=202)
def remediate(body: Correction,key: Key,request: Request,db: DB,owner: Owner):
    remote = request.app.state.remote
    data = body.model_dump(mode="json")
    signature = fingerprint(["remediation",data])
    payload = encoded(body.corrected_values)
    if len(payload)>1024*1024:
        raise HTTPException(413,"Correction exceeds 1 MiB")
    with request.app.state.run_lock:
        source = owned(db,owner,PipelineRun,body.source_run_id,True)
        version = db.get(DatasetVersion,source.version_id)
        sub = replay(db,owner,key,signature)
        if not sub:
            latest = published(db,owner,source.dataset_id,version.id)
            if latest.id!=source.id:
                raise HTTPException(409,"Select a record from the latest successful validation")
            if db.scalar(select(PipelineRun.id).where(PipelineRun.version_id==version.id,
                         PipelineRun.status.not_in(TERMINAL)).limit(1)):
                raise HTTPException(409,"Reconcile the active run before submitting a correction")
            rows = remote.read("quarantine",version,source,0,1,record_id=body.record_id)
            if not rows:
                raise HTTPException(404,"Quarantined record unavailable")
            if body.action=="correct":
                schema = remote.read("schema",version,source,0,1)
                fields = json.loads(schema[0]["schema_json"])["fields"]
                if {f["name"] for f in fields}!=set(body.corrected_values):
                    raise HTTPException(422,"Correction must contain the complete source field set")
            event_id = uid()
            event_path = f"{remote.root(version.dataset_id)}/remediation/{event_id}.json"
            event = dict(id=event_id,record_id=str(body.record_id),action=body.action,source_run_id=source.id,
                         actor_id=owner.id,proposed_at=utcnow().isoformat()+"Z",
                         payload_path=event_path if body.action=="correct" else None)
            sub = reserve(db,owner,remote,version,db.get(Pipeline,source.pipeline_id),key,signature,events=[event])
            db.add(RemediationEvent(id=event_id,source_run_id=source.id,actor_id=owner.id,record_id=event["record_id"],
                   action=body.action,payload_path=event["payload_path"],revalidation_run_id=sub.run_id))
            db.commit()
        event = sub.manifest["remediation"][-1]
        if not sub.ready:
            if event["payload_path"]:
                remote.upload(event["payload_path"],io.BytesIO(payload))
            sub.ready = True
            db.commit()
        return dict(dispatch(db,remote,sub),event_id=event["id"])
