"""Owner isolation, retryable notification delivery and ingestion freshness."""
from datetime import datetime,timedelta
from uuid import uuid4
from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.api.context import current
from app.core.config import Settings
from app.main import create_app
from app.models.metadata import Base, User, Dataset, DatasetVersion, Pipeline, PipelineRun
from app.services.monitoring import freshness_state, snapshot


def test_clock_boundary():
    start=datetime(2025,1,1)
    assert freshness_state(start,60,start+timedelta(hours=1))["status"]=="fresh"
    assert freshness_state(start,60,start+timedelta(hours=1,seconds=1))["status"]=="stale"
    assert freshness_state(None,60,start)["status"]=="unknown"
    assert freshness_state(start,None,start)["status"]=="unconfigured"


@pytest.fixture
def monitored(tmp_path):
    app=create_app(Settings(_env_file=None,database_url=f"sqlite:///{(tmp_path/'obs.db').as_posix()}",schedule_enabled=False))
    Base.metadata.create_all(app.state.engine)
    remote=MagicMock()
    remote.layout={"catalog":"workspace","gold_schema":"gold"}
    remote.query.return_value=[dict(schema_count=1,score=40.,ingested=datetime(2025,1,1),
                                   critical_count=1,drift_count=1)]
    app.state.remote=remote
    with Session(app.state.engine,expire_on_commit=False) as db:
        owner,other=[User(email=f"{name}@example.org",password_hash="unused") for name in ("owner","other")]
        db.add_all([owner,other]); db.flush()
        obj=Dataset(owner_id=owner.id,name="customers",expected_interval_minutes=1)
        db.add(obj); db.flush()
        pipe=Pipeline(dataset_id=obj.id,job_id=1,name="validation")
        version=DatasetVersion(dataset_id=obj.id,version_number=1,batch_id=str(uuid4()),source_name="customers.csv",
                               volume_path="/example",file_format="csv",size_bytes=5)
        db.add_all([pipe,version]); db.flush()
        run=PipelineRun(dataset_id=obj.id,version_id=version.id,pipeline_id=pipe.id,request_key="sample",
                        remote_run_id=1,status="succeeded",manifest_path="/example")
        db.add(run); db.commit()
        assert snapshot(db,version)["baseline"] is None
        later=DatasetVersion(dataset_id=obj.id,version_number=2)
        assert snapshot(db,later)["baseline"]["run_id"]==run.id
    app.dependency_overrides[current]=lambda:owner
    with TestClient(app) as client:
        yield client,remote,obj.id,run.id,other


def test_dedup_and_owner_scope(monitored):
    client,remote,dataset_id,run_id,other=monitored
    sync="/api/v1/alerts/sync"
    assert client.post(sync).json()["processed"]==1
    assert client.post(sync).json()["processed"]==0
    remote.query.assert_called_once()
    rows=client.get("/api/v1/alerts").json()["items"]
    assert {a["kind"] for a in rows}=={"schema_change","low_quality","critical_validation","data_drift","stale"}
    alert="/api/v1/alerts/"+rows[0]["id"]
    first=client.patch(alert,json={"acknowledged":True}).json()
    assert client.patch(alert,json={"acknowledged":True}).json()==first
    assert client.post(sync).json()["open"]==4
    assert client.get("/api/v1/lineage",params={"dataset_id":dataset_id,"run_id":run_id}).json()["origin"]=="application"
    client.app.dependency_overrides[current]=lambda:other
    assert client.patch(alert,json={"acknowledged":True}).status_code==404
    assert client.get("/api/v1/alerts").json()["items"]==[]
    assert client.get("/api/v1/lineage",params={"dataset_id":dataset_id}).status_code==404
    assert client.get(f"/api/v1/datasets/{dataset_id}/schema_events",params={"run_id":run_id}).status_code==404
    remote.read.assert_not_called()


def test_policy_and_retrospective_clock(monitored):
    client,_,dataset_id,_,_=monitored
    path="/api/v1/alerts/configurations"
    params={"dataset_id":dataset_id}
    assert client.put(path,params=params,json={"drift":{"min_sample":0}}).status_code==422
    assert client.put(path,params=params,json={"enabled_kinds":[],"interval_minutes":60}).status_code==200
    assert client.post("/api/v1/alerts/sync").json()["open"]==0
    state=client.get(f"/api/v1/datasets/{dataset_id}/freshness").json()
    assert state["status"]=="stale" and state["interval_minutes"]==60
