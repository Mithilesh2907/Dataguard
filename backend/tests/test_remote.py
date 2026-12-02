from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.integrations.databricks.client import Remote,state_of
from app.integrations.databricks.contracts import RemoteError, RemoteErrorKind


def test_sdk_submission_returns_immediate_id():
    adapter = Remote(Settings(_env_file=None))
    adapter.workspace = MagicMock()
    adapter.layout = {"catalog":"workspace","volume":"uploads"}
    adapter.workspace.jobs.run_now.return_value.response.run_id = 42
    manifest = {key:str(uuid4()) for key in ("dataset_id","version_id","batch_id","run_id")}
    manifest["contract_version"] = 1
    assert adapter.submit(5,manifest,"/volume/manifest.json")==42
    kwargs = adapter.workspace.jobs.run_now.call_args.kwargs
    assert kwargs["idempotency_token"]==manifest["run_id"]
    assert kwargs["job_parameters"]["batch_id"]==manifest["batch_id"]
    adapter.workspace.jobs.run_now.return_value.result.assert_not_called()


def test_provider_error_is_redacted():
    adapter = Remote(Settings(_env_file=None))
    adapter.workspace = MagicMock()
    adapter.workspace.jobs.get_run.side_effect = RuntimeError("private provider diagnostic")
    with pytest.raises(RemoteError) as failure:
        adapter.status(42)
    assert failure.value.kind==RemoteErrorKind.UNAVAILABLE
    assert "diagnostic" not in str(failure.value)


@pytest.mark.parametrize("life,result,expected",[
    ("PENDING",None,"queued"),("RUNNING",None,"running"),("TERMINATED","FAILED","failed"),
    ("TERMINATED","CANCELED","canceled"),("TERMINATED","SUCCESS","succeeded"),("SKIPPED",None,"skipped")])
def test_provider_states(life,result,expected):
    assert state_of(SimpleNamespace(life_cycle_state=SimpleNamespace(value=life),
                                   result_state=SimpleNamespace(value=result)))==expected


def test_sql_filters_are_bound_values():
    adapter = Remote(Settings(_env_file=None))
    adapter.layout = {"catalog":"workspace","quarantine_schema":"quarantine"}
    adapter.query = MagicMock(return_value=[])
    version = SimpleNamespace(id=str(uuid4()),dataset_id=str(uuid4()),batch_id=str(uuid4()))
    run = SimpleNamespace(id=str(uuid4()))
    adapter.read("quarantine",version,run,0,51,rule_id="parser")
    statement,params = adapter.query.call_args.args
    assert version.id not in statement and run.id not in statement and "parser" not in statement
    assert params["version_id"]==version.id and params["rule_id"]=="parser"
