from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, select
from app.api.context import DB, Owner, Offset, Limit, dataset, list_page, owned, page, public, utcnow
from app.models.metadata import (Alert, AlertConfiguration, Dataset, DatasetVersion, Pipeline,
                                PipelineRun, PipelineTask, Submission)
from app.schemas.requests import Input, Severity
from app.services.execution import TERMINAL, refresh
from app.services.monitoring import Kind, Policy, configuration, live_freshness, reconcile

router=APIRouter(tags=["observability"])


@router.get("/alerts/configurations")
def policy(dataset_id: UUID,db: DB,owner: Owner):
    return configuration(db,dataset(db,owner,dataset_id))


@router.put("/alerts/configurations")
def save_policy(dataset_id: UUID,body: Policy,db: DB,owner: Owner):
    obj=dataset(db,owner,dataset_id,True)
    obj.expected_interval_minutes=body.interval_minutes
    entry=db.scalar(select(AlertConfiguration).where(AlertConfiguration.dataset_id==obj.id,
                                                     AlertConfiguration.kind=="monitoring"))
    if not entry:
        entry=AlertConfiguration(dataset_id=obj.id,kind="monitoring")
        db.add(entry)
    entry.parameters=body.model_dump(mode="json",exclude={"interval_minutes"})
    db.commit()
    return body


@router.post("/alerts/sync")
def sync(request: Request,db: DB,owner: Owner):
    with request.app.state.run_lock:
        active=db.scalars(select(PipelineRun).join(Dataset).where(Dataset.owner_id==owner.id,
            PipelineRun.remote_run_id.is_not(None),PipelineRun.status.not_in(TERMINAL))
            .order_by(PipelineRun.created_at,PipelineRun.id).limit(10)).all()
        for run in active:
            refresh(db,request.app.state.remote,run)
        processed=reconcile(db,request.app.state.remote,owner.id)
        count=db.scalar(select(func.count(Alert.id)).join(Dataset).where(Dataset.owner_id==owner.id,
                        Dataset.archived_at.is_(None),Alert.acknowledged_at.is_(None)))
        return {"processed":processed,"open":count}


@router.get("/alerts")
def inbox(db: DB,owner: Owner,dataset_id: UUID | None=None,severity: Severity | None=None,
          kind: Kind | None=None,status: Literal["open","acknowledged","all"]="open",offset: Offset=0,limit: Limit=50):
    stmt=select(Alert).join(Dataset).where(Dataset.owner_id==owner.id)
    if dataset_id:
        stmt=stmt.where(Alert.dataset_id==dataset(db,owner,dataset_id).id)
    if kind:
        stmt=stmt.where(Alert.kind==kind)
    if severity:
        stmt=stmt.where(Alert.severity==severity)
    if status!="all":
        stmt=stmt.where(Alert.acknowledged_at.is_(None) if status=="open" else Alert.acknowledged_at.is_not(None))
    return list_page(db,stmt.order_by(Alert.created_at.desc(),Alert.id.desc()),offset,limit)


class Acknowledgement(Input):
    acknowledged: Literal[True]


@router.patch("/alerts/{id}")
def acknowledge(id: UUID,body: Acknowledgement,db: DB,owner: Owner):
    alert=owned(db,owner,Alert,id)
    if alert.acknowledged_at is None:
        alert.acknowledged_at=utcnow()
        alert.acknowledged_by=owner.id
        db.commit()
    return public(alert)


@router.get("/datasets/{id}/freshness")
def freshness(id: UUID,request: Request,db: DB,owner: Owner):
    obj=dataset(db,owner,id)
    with request.app.state.run_lock:
        return live_freshness(db,obj,request.app.state.remote)


@router.get("/datasets/{id}/schema-history")
def history(id: UUID,db: DB,owner: Owner,offset: Offset=0,limit: Limit=50):
    obj=dataset(db,owner,id)
    records=db.execute(select(PipelineRun,DatasetVersion,Submission).join(DatasetVersion,
        DatasetVersion.id==PipelineRun.version_id).outerjoin(Submission,Submission.run_id==PipelineRun.id)
        .where(PipelineRun.dataset_id==obj.id,PipelineRun.status.in_(["succeeded","failed","skipped","canceled"]))
        .order_by(DatasetVersion.version_number.desc(),PipelineRun.created_at.desc(),PipelineRun.id.desc())
        .offset(offset).limit(limit+1)).all()
    return page([dict(run_id=r.id,status=r.status,version_number=v.version_number,version_id=v.id,
                      source_name=v.source_name,batch_id=v.batch_id,created_at=r.created_at,
                      baseline=s.manifest.get("baseline") if s else None) for r,v,s in records],offset,limit)


@router.get("/lineage")
def lineage(dataset_id: UUID,db: DB,owner: Owner,run_id: UUID | None=None):
    obj=dataset(db,owner,dataset_id)
    if run_id:
        run=owned(db,owner,PipelineRun,run_id)
        if run.dataset_id!=obj.id:
            raise HTTPException(404,"Run unavailable")
    else:
        run=db.scalar(select(PipelineRun).where(PipelineRun.dataset_id==obj.id)
                      .order_by(PipelineRun.created_at.desc(),PipelineRun.id.desc()).limit(1))
    nodes=[dict(id="source",label=obj.name,detail="Registered source",level=0,state="registered")]
    edges=[]
    if run:
        version=db.get(DatasetVersion,run.version_id)
        pipeline=db.get(Pipeline,run.pipeline_id)
        attempts=db.scalars(select(PipelineTask).where(PipelineTask.run_id==run.id)
                            .order_by(PipelineTask.attempt)).all()
        states={t.task_key:t.status for t in attempts}
        sub=db.get(Submission,run.id)
        def node(key,label,detail,level,task,parents):
            nodes.append(dict(id=key,label=label,detail=detail,level=level,state=states.get(task,"configured")))
            edges.extend(dict(source=p,target=key) for p in parents)
        node("file",version.source_name,f"Volume · batch {version.batch_id}",1,"ingest",["source"])
        node("bronze","Bronze records","Immutable batch",2,"ingest",["file"])
        node("validation",pipeline.name,f"Job {pipeline.job_id} · run {run.id}",3,"evaluate",["bronze"])
        if sub:
            refs={r["parameters"]["dataset_id"] for r in sub.manifest["rules"] if r["rule_type"]=="referential_integrity"}
            for ref in sorted(refs):
                related=db.get(Dataset,ref)
                if related and related.owner_id==owner.id:
                    nodes.append(dict(id=ref,label=related.name,detail="Reference dataset",level=2,state="configured"))
                    edges.append(dict(source=ref,target="validation"))
        node("silver","Silver records","Validated rows",4,"split",["validation"])
        node("quarantine","Quarantine","Rejected rows",4,"split",["validation"])
        node("gold","Gold quality","Published metrics" if run.status=="succeeded" else "Quality metrics",
             5,"gold",["silver","quarantine"])
    return dict(origin="application",dataset_id=obj.id,run_id=run.id if run else None,
                run_status=run.status if run else None,nodes=nodes,edges=edges)
