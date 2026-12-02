"""Bound incoming bodies before multipart parsing; redact error and access output."""
import logging
import time
from uuid import uuid4

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteError
from sqlalchemy.exc import IntegrityError, OperationalError
from app.integrations.databricks.contracts import RemoteError, RemoteErrorKind


def error(request,status,code,message,headers=None):
    return JSONResponse(status_code=status,headers=headers,content={"error":{
        "code":code,"message":message,"request_id":request.state.request_id}})


class RequestLimit:
    def __init__(self,app,maximum):
        self.app = app
        self.maximum = maximum

    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":
            return await self.app(scope,receive,send)
        scope.setdefault("state",{})["request_id"] = uuid4().hex
        total = 0
        maximum = self.maximum
        async def bounded():
            nonlocal total
            event = await receive()
            total += len(event.get("body",b""))
            if total>maximum:
                raise HTTPException(413,"Request exceeds configured limit")
            return event
        start = time.monotonic()
        async def logged(event):
            if event["type"]=="http.response.start":
                elapsed = int((time.monotonic()-start)*1000)
                logging.getLogger("dataguard.http").info("request_id=%s method=%s status=%s duration_ms=%s",
                    scope["state"]["request_id"],scope["method"],event["status"],elapsed)
            await send(event)
        await self.app(scope,bounded,logged)


def install_handlers(app):
    @app.exception_handler(StarletteError)
    async def http(req: Request,exc):
        return error(req,exc.status_code,f"http_{exc.status_code}",str(exc.detail),exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation(req: Request,exc):
        fields = [str(e["loc"][-1]) for e in exc.errors() if e["loc"]]
        return error(req,422,"invalid_input","Invalid input fields: "+", ".join(fields[:12]))

    @app.exception_handler(IntegrityError)
    async def conflict(req: Request,exc):
        return error(req,409,"metadata_conflict","Conflicting metadata or request key")

    @app.exception_handler(OperationalError)
    async def database(req: Request,exc):
        return error(req,503,"metadata_unavailable","Check database availability and Alembic revision")

    @app.exception_handler(RemoteError)
    async def remote(req: Request,exc):
        if exc.kind==RemoteErrorKind.RATE_LIMITED:
            return error(req,429,"remote_rate_limited","Workspace request throttled",{"Retry-After":"30"})
        return error(req,503,"remote_"+exc.kind.value,"Check backend workspace configuration, permissions and compute in SETUP.md")
