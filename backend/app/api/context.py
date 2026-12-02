from datetime import datetime, timezone
from hashlib import sha256
from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.metadata import Dataset, LoginSession, User


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def session(request: Request):
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db


DB = Annotated[Session, Depends(session)]
bearer = HTTPBearer(auto_error=False)


def current(db: DB, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if credentials:
        digest = sha256(credentials.credentials.encode()).hexdigest()
        token = db.get(LoginSession,digest)
        if token and token.expires_at > utcnow():
            return db.get(User,token.user_id)
    raise HTTPException(401,"Valid bearer token required",headers={"WWW-Authenticate":"Bearer"})


Owner = Annotated[User, Depends(current)]
Offset = Annotated[int, Query(ge=0)]
Limit = Annotated[int, Query(ge=1,le=200)]


def dataset(db, owner, dataset_id, writable=False):
    obj = db.scalar(select(Dataset).where(Dataset.owner_id==owner.id,Dataset.id==str(dataset_id)))
    if not obj:
        raise HTTPException(404,"Dataset unavailable")
    if writable and obj.archived_at:
        raise HTTPException(409,"Dataset is archived")
    return obj


def owned(db,owner,model,key,writable=False):
    obj = db.get(model,str(key))
    if not obj:
        raise HTTPException(404,"Resource unavailable")
    dataset(db,owner,obj.dataset_id,writable)
    return obj


def public(obj):
    private = {"password_hash","volume_path","manifest_path","payload_path"}
    values = {c.name:getattr(obj,c.name) for c in obj.__table__.columns if c.name not in private}
    for key,value in values.items():
        if isinstance(value,datetime) and value.tzinfo is None:
            values[key] = value.replace(tzinfo=timezone.utc)
    return values


def page(items,offset,limit):
    return dict(items=items[:limit],offset=offset,limit=limit,has_more=len(items)>limit)


def list_page(db,stmt,offset,limit):
    rows = db.scalars(stmt.offset(offset).limit(limit+1)).all()
    return page([public(row) for row in rows],offset,limit)
