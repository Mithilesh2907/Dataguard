import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.parametrize("host,expected", [(None, "unconfigured"), ("https://workspace.invalid", "unverified")])
def test_liveness_is_local_and_has_only_public_fields(host, expected, tmp_path):
    database = tmp_path / "unused.db"
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{database.as_posix()}",
        databricks_host=host,
    )
    with TestClient(create_app(settings)) as client:
        result = client.get("/api/v1/health")

    assert result.status_code == 200
    assert result.json() == {"status": "ok", "databricks": expected}
    assert not database.exists()


def test_cors_allows_only_configured_frontend():
    origin = "http://127.0.0.1:5173"
    client = TestClient(create_app(Settings(_env_file=None, cors_origins=[origin])))
    allowed = client.get("/api/v1/health", headers={"Origin": origin})
    other = client.get("/api/v1/health", headers={"Origin": "https://other.invalid"})
    assert allowed.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-origin" not in other.headers
