from fastapi import APIRouter, Request
from pydantic import Field
from sqlalchemy import select
from app.api.context import DB, Owner
from app.models.metadata import ApplicationSetting
from app.schemas.requests import Input

router = APIRouter(tags=["settings"])


class Defaults(Input):
    page_size: int = Field(50,ge=1,le=200)


def get_defaults(db,owner):
    return db.scalar(select(ApplicationSetting).where(ApplicationSetting.user_id==owner.id,
                                                      ApplicationSetting.key=="defaults"))


@router.get("/settings")
def settings(request: Request,db: DB,owner: Owner):
    obj = get_defaults(db,owner)
    return dict(defaults=obj.value if obj else Defaults().model_dump(),
                databricks="unverified" if request.app.state.settings.databricks_host else "unconfigured",
                schedule_enabled=request.app.state.settings.schedule_enabled)


@router.patch("/settings")
def update(body: Defaults,db: DB,owner: Owner):
    obj = get_defaults(db,owner)
    if not obj:
        obj = ApplicationSetting(user_id=owner.id,key="defaults")
        db.add(obj)
    obj.value = body.model_dump()
    db.commit()
    return obj.value


@router.post("/settings/connection-check")
def connection(request: Request,owner: Owner):
    request.app.state.remote.verify_access()
    return {"databricks":"connected"}
