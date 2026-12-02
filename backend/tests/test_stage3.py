"""HTTP integration against disposable SQLite and a mocked workspace. No network."""
from datetime import datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.integrations.databricks.contracts import RemoteError, RemoteErrorKind, RunStatus
from app.main import create_app
from app.models.metadata import Base


@pytest.fixture
def api(tmp_path):
    app = create_app(Settings(_env_file=None,database_url=f"sqlite:///{(tmp_path/'metadata.db').as_posix()}",
                              databricks_job_id=7,schedule_enabled=False))
    Base.metadata.create_all(app.state.engine)
    remote = MagicMock()
    remote.root.side_effect = lambda id:"/Volumes/workspace/bronze/uploads/datasets/"+id
    remote.submit.side_effect = iter(range(123,140))
    remote.status.return_value = RunStatus("succeeded",datetime(2025,1,1),datetime(2025,1,1,0,0,1),())
    app.state.remote = remote
    with TestClient(app) as client:
        yield client,remote


def sign_in(client,email):
    password = str(uuid4())
    credentials = dict(email=email,password=password)
    assert client.post("/api/v1/auth/register",json=credentials).status_code==201
    result = client.post("/api/v1/auth/login",json=credentials)
    return {"Authorization":"Bearer "+result.json()["access_token"]}


def upload(client,headers,content=b"id\n1\n"):
    return client.post("/api/v1/datasets",headers=dict(headers,**{"Idempotency-Key":"sample-upload"}),
                       files={"file":("sample.csv",content,"text/csv")},data={"name":"Customers"})


def test_replay_access_and_publication(api):
    client,remote = api
    owner = sign_in(client,"owner@example.org")
    other = sign_in(client,"other@example.org")
    first = upload(client,owner)
    assert first.status_code==202
    refs = first.json()
    assert upload(client,owner).json()==refs
    assert upload(client,owner,b"id\n2\n").status_code==409
    remote.submit.assert_called_once()
    path = "/api/v1/runs/"+refs["run_id"]
    assert client.get(path,headers=other).status_code==404
    remote.status.assert_not_called()
    assert client.get(path,headers=owner).json()["status"]=="succeeded"
    assert client.get(path,headers=owner).json()["duration_seconds"]==1
    remote.status.assert_called_once()
    route = "/api/v1/datasets/"+refs["dataset_id"]+"/quality"
    assert client.get(route,headers=other).status_code==404
    remote.read.assert_not_called()
    remote.read.return_value = [{"valid_records":1}]
    assert client.get(route,headers=owner).json()["items"]==[{"valid_records":1}]


def test_recover_interrupted_submission(api):
    client,remote = api
    owner = sign_in(client,"recover@example.org")
    remote.submit.side_effect = [RemoteError(RemoteErrorKind.UNAVAILABLE),321]
    assert upload(client,owner).status_code==503
    result = upload(client,owner)
    assert result.status_code==202
    first,second = remote.submit.call_args_list
    assert first.args==second.args
    assert client.get("/api/v1/datasets",headers=owner).json()["items"][0]["id"]==result.json()["dataset_id"]


def test_invalid_rule_and_remediation(api):
    client,remote = api
    owner = sign_in(client,"quality@example.org")
    refs = upload(client,owner).json()
    bad = dict(dataset_id=refs["dataset_id"],name="range",rule_type="range",parameters={"min":3,"max":1},
               target_columns=["age"])
    assert client.post("/api/v1/rules",headers=owner,json=bad).status_code==422
    client.get("/api/v1/runs/"+refs["run_id"],headers=owner)
    record = str(uuid4())
    remote.read.side_effect = [[{"record_id":record}],[{"schema_json":'{"fields":[{"name":"age"}]}'}]]
    data = dict(source_run_id=refs["run_id"],record_id=record,action="correct",corrected_values={"age":"21"})
    headers = dict(owner,**{"Idempotency-Key":"correct-age"})
    first = client.post("/api/v1/remediation",json=data,headers=headers)
    assert first.status_code==202
    assert client.post("/api/v1/remediation",json=data,headers=headers).json()==first.json()
    manifest = remote.submit.call_args.args[1]
    assert manifest["remediation"][0]["record_id"]==record
    assert "corrected_values" not in manifest["remediation"][0]


def test_public_routes_and_upload_limit(api):
    client,remote = api
    assert client.get("/api/v1/datasets").status_code==401
    assert client.post("/api/v1/auth/login",json={"email":"broken","password":"short"}).status_code==422
    owner = sign_in(client,"limits@example.org")
    client.app.state.settings.upload_limit_bytes = 3
    assert upload(client,owner).status_code==413
    remote.upload.assert_not_called()
