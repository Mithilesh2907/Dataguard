"""Optional single-process scheduler. Every tick uses the normal run reservation path."""
import logging
import time
from threading import Event, Thread

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.pipelines import submit_version
from app.models.metadata import Dataset, DatasetVersion, Pipeline, PipelineRun, User
from app.services.execution import TERMINAL, fingerprint, refresh
from app.services.monitoring import reconcile

log = logging.getLogger("dataguard.scheduler")


def tick(app):
    with app.state.run_lock, Session(app.state.engine,expire_on_commit=False) as db:
        running=db.scalars(select(PipelineRun).where(PipelineRun.remote_run_id.is_not(None),
             PipelineRun.status.not_in(TERMINAL)).order_by(PipelineRun.created_at).limit(10)).all()
        for run in running:
            try:
                refresh(db,app.state.remote,run)
            except Exception:
                db.rollback()
                log.warning("run status unavailable")
        try:
            reconcile(db,app.state.remote)
        except Exception:
            db.rollback()
            log.warning("observability refresh deferred")
    with Session(app.state.engine) as db:
        pipelines = db.scalars(select(Pipeline.id).join(Dataset).where(Dataset.archived_at.is_(None))).all()
    for pipeline_id in pipelines:
        with app.state.run_lock, Session(app.state.engine,expire_on_commit=False) as db:
            p = db.get(Pipeline,pipeline_id)
            if not p or not p.schedule:
                continue
            obj = db.get(Dataset,p.dataset_id)
            if obj.archived_at:
                continue
            version = db.scalar(select(DatasetVersion).where(DatasetVersion.dataset_id==obj.id)
                                .order_by(DatasetVersion.version_number.desc()).limit(1))
            if not version:
                continue
            try:
                active = db.scalar(select(PipelineRun).where(PipelineRun.version_id==version.id,
                                                             PipelineRun.status.not_in(TERMINAL)).limit(1))
                if active:
                    refresh(db,app.state.remote,active)
                    if active.status not in TERMINAL:
                        continue
                period = p.schedule["interval_minutes"]*60
                key = fingerprint(["schedule",p.id,period,int(time.time())//period])
                submit_version(db,db.get(User,obj.owner_id),app.state.remote,p,version,key,
                               fingerprint(["scheduled-run",p.id,key]))
            except HTTPException as exc:
                log.warning("schedule request deferred",extra={"status":exc.status_code})
            except Exception:
                log.warning("schedule run unavailable")


def start_scheduler(app):
    stop = Event()

    def worker():
        while not stop.wait(60):
            try:
                tick(app)
            except Exception:
                log.warning("schedule metadata unavailable")
    thread = Thread(target=worker,name="dataguard-schedules",daemon=True)
    thread.start()
    return stop,thread
