import json
import re
from pathlib import PurePath
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Header, HTTPException, Request, UploadFile
from sqlalchemy import func, select

from app.api.context import DB, Owner, Limit, Offset, dataset, list_page, public, utcnow
from app.integrations.databricks.client import digest
from app.models.metadata import Dataset, DatasetVersion, Pipeline, PipelineRun
from app.schemas.requests import DatasetEdit
from app.services.execution import TERMINAL, dispatch, fingerprint, replay, reserve, uid

router = APIRouter(tags=["datasets"])
Key = Annotated[str,Header(alias="Idempotency-Key",min_length=1,max_length=64,pattern=r"^[a-zA-Z0-9_.:-]+$")]


@router.get("/datasets")
def datasets(db: DB,owner: Owner,offset: Offset=0,limit: Limit=50,search: str="",archived: bool=False):
    stmt = select(Dataset).where(Dataset.owner_id==owner.id,Dataset.name.contains(search,autoescape=True))
    stmt = stmt.where(Dataset.archived_at.is_not(None) if archived else Dataset.archived_at.is_(None))
    return list_page(db,stmt.order_by(Dataset.name,Dataset.id),offset,limit)


@router.get("/datasets/{id}")
def detail(id: UUID,db: DB,owner: Owner):
    return public(dataset(db,owner,id))


@router.patch("/datasets/{id}")
def edit(id: UUID,body: DatasetEdit,db: DB,owner: Owner):
    obj = dataset(db,owner,id)
    if body.archive is not None:
        if not body.confirm:
            raise HTTPException(422,"Confirm archive status change")
        obj.archived_at = utcnow() if body.archive else None
    for key in ("name","description"):
        if getattr(body,key) is not None:
            setattr(obj,key,getattr(body,key))
    db.commit()
    return public(obj)


@router.delete("/datasets/{id}",status_code=204)
def remove(id: UUID,db: DB,owner: Owner,confirm: bool=False):
    obj = dataset(db,owner,id)
    if not confirm:
        raise HTTPException(422,"Explicit confirmation required")
    if db.scalar(select(DatasetVersion.id).where(DatasetVersion.dataset_id==obj.id).limit(1)):
        raise HTTPException(409,"Retained versions require archival")
    db.delete(obj)
    db.commit()


@router.get("/datasets/{id}/versions")
def versions(id: UUID,db: DB,owner: Owner,offset: Offset=0,limit: Limit=50):
    obj = dataset(db,owner,id)
    return list_page(db,select(DatasetVersion).where(DatasetVersion.dataset_id==obj.id)
                     .order_by(DatasetVersion.version_number.desc()),offset,limit)


def upload(request,db,owner,key,file,options,name,description,id=None):
    remote = request.app.state.remote
    settings = request.app.state.settings
    if not settings.databricks_job_id:
        raise HTTPException(503,"Configure the Lakeflow job in SETUP.md")
    filename = file.filename or ""
    if not re.fullmatch(r"[\w .-]{1,200}",filename) or filename.startswith("."):
        raise HTTPException(422,"Invalid filename")
    fmt = PurePath(filename).suffix.lower().lstrip(".")
    if fmt not in {"csv","json","parquet"}:
        raise HTTPException(422,"Unsupported file format")
    try:
        opts = json.loads(options)
        allowed = {"csv":{"delimiter","encoding","header"},"json":{"multiLine"},"parquet":set()}
        if not isinstance(opts,dict) or set(opts)-allowed[fmt]:
            raise ValueError()
        if opts.get("encoding","utf-8") not in ("utf-8","utf-8-sig","utf-16","latin-1","cp1252"):
            raise ValueError()
        if type(opts.get("header",True))!=bool or type(opts.get("multiLine",False))!=bool:
            raise ValueError()
        if opts.get("delimiter",",") not in [",",";","|","\t"]:
            raise ValueError()
    except (TypeError,ValueError):
        raise HTTPException(422,"Invalid reader options") from None
    stream = file.file
    size = stream.seek(0,2)
    if not size or size>min(settings.upload_limit_bytes,50*1024*1024):
        raise HTTPException(413,"Upload is empty or exceeds the configured limit")
    stream.seek(0)
    head = stream.read(4)
    if (fmt=="parquet")!=(head==b"PAR1"):
        raise HTTPException(422,"Content does not match file extension")
    stream.seek(0)
    sig = fingerprint(["upload",str(id),name,description,filename,opts,digest(stream)])
    with request.app.state.run_lock:
        sub = replay(db,owner,key,sig)
        if not sub:
            if id:
                obj = dataset(db,owner,id,True)
                if db.scalar(select(PipelineRun.id).where(PipelineRun.dataset_id==obj.id,
                             PipelineRun.status.not_in(TERMINAL)).limit(1)):
                    raise HTTPException(409,"Finish and reconcile the earlier run before selecting a version baseline")
                pipeline = db.scalar(select(Pipeline).where(Pipeline.dataset_id==obj.id).order_by(Pipeline.created_at,Pipeline.id))
            else:
                obj = Dataset(id=uid(),owner_id=owner.id,name=name,description=description)
                db.add(obj)
                db.flush()
                pipeline = Pipeline(id=uid(),dataset_id=obj.id,name="Ingestion",job_id=settings.databricks_job_id)
                db.add(pipeline)
            number = db.scalar(select(func.max(DatasetVersion.version_number)).where(DatasetVersion.dataset_id==obj.id)) or 0
            batch = uid()
            version = DatasetVersion(id=uid(),dataset_id=obj.id,batch_id=batch,version_number=number+1,
                volume_path=f"{remote.root(obj.id)}/batches/{batch}/source.{fmt}",source_name=filename,file_format=fmt,
                size_bytes=size,reader_options=opts)
            db.add(version)
            db.flush()
            sub = reserve(db,owner,remote,version,pipeline,key,sig)
            db.commit()
        if not sub.ready:
            remote.upload(sub.manifest["source_path"],stream)
            sub.ready = True
            db.commit()
        return dispatch(db,remote,sub)


@router.post("/datasets",status_code=202)
def create(request: Request,db: DB,owner: Owner,key: Key,file: UploadFile=File(),
           name: str=Form(min_length=1,max_length=160),description: str=Form("",max_length=2000),
           reader_options: str=Form("{}",max_length=1000)):
    return upload(request,db,owner,key,file,reader_options,name,description)


@router.post("/datasets/{id}/versions",status_code=202)
def add_version(id: UUID,request: Request,db: DB,owner: Owner,key: Key,file: UploadFile=File(),
                reader_options: str=Form("{}",max_length=1000)):
    return upload(request,db,owner,key,file,reader_options,None,None,id)
