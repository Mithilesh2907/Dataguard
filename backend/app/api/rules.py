from uuid import UUID
from fastapi import APIRouter, HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from app.api.context import DB, Owner, Limit, Offset, dataset, list_page, owned, public
from app.models.metadata import Dataset, ValidationRule
from app.schemas.requests import Rule
from app.services.execution import reference

router = APIRouter(tags=["rules"])


@router.get("/rules")
def rules(db: DB,owner: Owner,dataset_id: UUID | None=None,offset: Offset=0,limit: Limit=50):
    stmt = select(ValidationRule).join(Dataset).where(Dataset.owner_id==owner.id)
    if dataset_id:
        stmt = stmt.where(ValidationRule.dataset_id==str(dataset_id))
    return list_page(db,stmt.order_by(ValidationRule.created_at,ValidationRule.id),offset,limit)


@router.post("/rules",status_code=201)
def create(body: Rule,db: DB,owner: Owner):
    dataset(db,owner,body.dataset_id,True)
    data = body.model_dump(mode="json")
    reference(db,owner,data)
    obj = ValidationRule(**data)
    db.add(obj)
    db.commit()
    return public(obj)


@router.patch("/rules/{id}")
def edit(id: UUID,body: dict,db: DB,owner: Owner):
    obj = owned(db,owner,ValidationRule,id,True)
    if set(body)-(Rule.model_fields.keys()-{"dataset_id"}):
        raise HTTPException(422,"Unknown or immutable rule field")
    try:
        data = Rule.model_validate({**{k:getattr(obj,k) for k in Rule.model_fields},**body}).model_dump(mode="json")
    except ValidationError:
        raise HTTPException(422,"Invalid rule configuration") from None
    reference(db,owner,data)
    for k,v in data.items():
        setattr(obj,k,v)
    db.commit()
    return public(obj)


@router.delete("/rules/{id}",status_code=204)
def remove(id: UUID,db: DB,owner: Owner,confirm: bool=False):
    obj = owned(db,owner,ValidationRule,id,True)
    if not confirm:
        raise HTTPException(422,"Confirm deletion")
    db.delete(obj)
    db.commit()
