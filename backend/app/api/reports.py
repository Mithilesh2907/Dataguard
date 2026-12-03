import csv
import io
import json
from itertools import chain
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.api.context import DB, Owner, Limit, Offset, dataset, page, public
from app.api.observability import lineage
from app.models.metadata import Alert, Dataset, DatasetVersion, PipelineRun
from app.schemas.requests import Severity
from app.services.execution import published

router = APIRouter(tags=["reports"])


def selection(db,owner,id,version_id,run_id,kind=None):
    if run_id and kind in {"schema","schema_events","task_metrics"}:
        dataset(db,owner,id)
        run=db.get(PipelineRun,str(run_id))
        if not run or run.dataset_id!=str(id) or (version_id and run.version_id!=str(version_id)):
            raise HTTPException(404,"Run unavailable")
        if run.status not in {"succeeded","failed","canceled","skipped"}:
            raise HTTPException(409,"Select a terminal run for diagnostic history")
        return db.get(DatasetVersion,run.version_id),run
    run = published(db,owner,id,version_id,run_id)
    return db.get(DatasetVersion,run.version_id),run


def read(request,db,owner,id,version_id,run_id,kind,offset,limit,**filters):
    version,run = selection(db,owner,id,version_id,run_id,kind)
    rows = request.app.state.remote.read(kind,version,run,offset,limit+1,**filters)
    return dict(page(rows,offset,limit),dataset_id=run.dataset_id,version_id=version.id,run_id=run.id)


@router.get("/datasets/{id}/preview")
def preview(id: UUID,request: Request,db: DB,owner: Owner,version_id: UUID | None=None,run_id: UUID | None=None,
            layer: Literal["bronze","silver"]="bronze",offset: Offset=0,limit: Limit=50):
    result = read(request,db,owner,id,version_id,run_id,layer,offset,limit)
    version = db.get(DatasetVersion,result["version_id"])
    run = db.get(PipelineRun,result["run_id"])
    snapshot = request.app.state.remote.read("schema",version,run,0,1)
    result["source_columns"] = json.loads(snapshot[0]["schema_json"])["fields"] if snapshot else []
    return result


def report_route(kind):
    def endpoint(id: UUID,request: Request,db: DB,owner: Owner,version_id: UUID | None=None,
                 run_id: UUID | None=None,offset: Offset=0,limit: Limit=50):
        return read(request,db,owner,id,version_id,run_id,kind,offset,limit)
    router.add_api_route("/datasets/{id}/"+kind,endpoint,methods=["GET"],name="dataset_"+kind)


for kind in ("schema","profile","quality","violations","schema_events","drift","freshness_checks","task_metrics"):
    report_route(kind)


@router.get("/quarantine")
def quarantine(dataset_id: UUID,request: Request,db: DB,owner: Owner,version_id: UUID | None=None,
               run_id: UUID | None=None,severity: Severity | None=None,rule_id: str | None=None,
               offset: Offset=0,limit: Limit=50):
    return read(request,db,owner,dataset_id,version_id,run_id,"quarantine",offset,limit,severity=severity,rule_id=rule_id)


def csv_field(value):
    if isinstance(value,(dict,list)):
        value = json.dumps(value,ensure_ascii=False,default=str)
    if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@")):
        return "'"+value
    return value


@router.get("/exports")
def export(dataset_id: UUID,report: Literal["silver","quarantine","profile","quality","violations","runs","schema","schema_events","drift","freshness_checks","task_metrics","alerts","lineage","remediation_history"],
           request: Request,db: DB,owner: Owner,format: Literal["csv","json"]="csv",run_id: UUID | None=None,
           offset: Offset=0,limit: int=Query(1000,ge=1,le=5000)):
    dataset(db,owner,dataset_id)
    if report=="lineage":
        graph=lineage(dataset_id,db,owner,run_id)
        parents={}
        for edge in graph["edges"]:
            parents.setdefault(edge["target"],[]).append(edge["source"])
        pages=iter([[dict(node,origin="application",run_id=graph["run_id"],upstream=parents.get(node["id"],[]))
                     for node in graph["nodes"][offset:offset+limit]]])
    elif report=="alerts":
        pages=iter([[public(a) for a in db.scalars(select(Alert).where(Alert.dataset_id==str(dataset_id))
                    .order_by(Alert.created_at,Alert.id).offset(offset).limit(limit))]])
    elif report=="runs":
        metadata = [public(r) for r in db.scalars(select(PipelineRun).where(PipelineRun.dataset_id==str(dataset_id))
                    .order_by(PipelineRun.created_at,PipelineRun.id).offset(offset).limit(limit))]
        pages = iter([metadata])
    else:
        version,run = selection(db,owner,dataset_id,None,run_id,report)
        remote = request.app.state.remote
        def fetch_pages():
            position = 0
            while position < limit:
                size = min(100,limit-position)
                batch = remote.read(report,version,run,offset+position,size)
                yield batch
                position += len(batch)
                if len(batch)<size:
                    break
        pages = fetch_pages()
    # Resolve the first page before sending HTTP headers so connection errors have a status.
    first_page = next(pages,[])
    def stream():
        first = True
        buf = io.StringIO(newline="")
        writer = None
        if format=="json":
            yield "["
        for batch in chain([first_page],pages):
            for raw in batch:
                row = jsonable_encoder(raw)
                if format=="json":
                    yield ("" if first else ",")+json.dumps(row,ensure_ascii=False)
                else:
                    if writer is None:
                        writer = csv.DictWriter(buf,fieldnames=list(row))
                        writer.writeheader()
                    writer.writerow({k:csv_field(v) for k,v in row.items()})
                    yield buf.getvalue()
                    buf.seek(0)
                    buf.truncate()
                first = False
        if format=="json":
            yield "]"
    return StreamingResponse(stream(),media_type="text/csv" if format=="csv" else "application/json",
                    headers={"Content-Disposition":f'attachment; filename="{dataset_id}-{report}.{format}"'})


@router.get("/dashboard")
def dashboard(request: Request,db: DB,owner: Owner):
    scope = (Dataset.owner_id==owner.id,Dataset.archived_at.is_(None))
    source_count = db.scalar(select(func.count()).select_from(Dataset).where(*scope))
    scoped = select(PipelineRun).join(Dataset).where(*scope)
    runs = db.scalars(scoped.order_by(PipelineRun.created_at.desc(),PipelineRun.id.desc()).limit(10)).all()
    successes = db.scalars(scoped.where(PipelineRun.status=="succeeded").order_by(
        PipelineRun.ended_at.desc(),PipelineRun.id.desc()).limit(30)).all()
    counts = dict(db.execute(select(PipelineRun.status,func.count()).join(Dataset).where(*scope)
                             .group_by(PipelineRun.status)).all())
    ranking = func.row_number().over(partition_by=PipelineRun.dataset_id,
                                     order_by=(PipelineRun.ended_at.desc(),PipelineRun.id.desc()))
    ranked = select(PipelineRun.id,ranking.label("position")).join(Dataset).where(
        *scope,PipelineRun.status=="succeeded").subquery()
    latest = db.scalars(select(ranked.c.id).where(ranked.c.position==1)).all()
    identifiers = list(set(latest) | {r.id for r in successes})
    summaries = {}
    remote = request.app.state.remote
    for start in range(0,len(identifiers),200):
        params = {f"r{i}":v for i,v in enumerate(identifiers[start:start+200])}
        slots = ",".join(":"+k for k in params)
        table = "{catalog}.{gold_schema}.dataset_quality".format(**remote.layout)
        for row in remote.query(f"SELECT * FROM {table} WHERE run_id IN ({slots})",params):
            summaries[row["run_id"]] = row
    if any(k not in summaries for k in identifiers):
        raise HTTPException(503,"Published quality metrics unavailable")
    rows = [summaries[k] for k in latest]
    total = sum(r["total_records"] for r in rows)
    invalid = sum(r["invalid_records"] for r in rows)
    finished = sum(counts.get(state,0) for state in ("succeeded","failed","canceled","skipped"))
    return dict(registered_datasets=source_count,total_records=total,invalid_records=invalid,
        quality_score=100*(total-invalid)/total if total else None,
        pipeline_success_rate=100*counts.get("succeeded",0)/finished if finished else None,
        recent_runs=[public(r) for r in runs[:10]],quality_trend=[summaries[r.id] for r in reversed(successes[:30])],
        datasets_requiring_attention=[r["dataset_id"] for r in rows if r["invalid_records"]],
        active_alerts=db.scalar(select(func.count(Alert.id)).join(Dataset).where(*scope,Alert.acknowledged_at.is_(None))))
