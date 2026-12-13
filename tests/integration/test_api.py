from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from leadlist.api import create_app
from leadlist.models import RunConfig
from leadlist.pipeline import Deps, run
from leadlist.settings import Settings
from leadlist.store import ControlStore
from tests.fakes import FakeMx

KEY = "k" * 32
CSV = "name,website,country\nAcme GmbH,https://acme.de,DE\nAcme AG,acme.de,DE\nBeta Ltd,https://beta.co.uk,GB\n"


@pytest.fixture
def api(tmp_path: Path):
    (tmp_path / "in.csv").write_text(CSV, encoding="utf-8")
    settings = Settings(data_dir=tmp_path, api_keys=KEY)
    queued: list[str] = []

    def enqueue(config_json: str) -> None:  # stands in for the Huey worker: runs at once
        queued.append(config_json)
        deps = Deps(control=ControlStore(settings.control_db), data_dir=tmp_path, mx=FakeMx(accept_all=True))
        run(RunConfig.model_validate_json(config_json), deps)

    client = TestClient(create_app(settings, enqueue=enqueue))
    body = {"name": "api test", "csv_files": [str(tmp_path / "in.csv")], "crawl": False}
    return client, body, queued


H = {"X-API-Key": KEY}


def test_submit_run_and_download(api) -> None:
    client, body, queued = api
    r = client.post("/v1/runs", json=body, headers=H)
    assert r.status_code == 202 and r.json()["created"] is True
    rid = r.json()["run_id"]
    status = client.get(f"/v1/runs/{rid}", headers=H).json()
    assert status["state"] == "done" and status["counts"]["leads"] == 2

    x = client.get(f"/v1/runs/{rid}/export", headers=H)
    assert x.status_code == 200 and x.content[:2] == b"PK"  # xlsx is a zip
    c = client.get(f"/v1/runs/{rid}/export?format=csv", headers=H)
    assert c.text.lstrip("﻿").startswith("Score,Company")

    again = client.post("/v1/runs", json=body, headers=H)
    assert again.json() == {"run_id": rid, "state": "done", "created": False}
    assert len(queued) == 1  # same config, no second job


def test_auth_validation_and_errors_are_problems(api) -> None:
    client, body, _ = api
    r = client.post("/v1/runs", json=body)
    assert r.status_code == 401 and r.headers["content-type"] == "application/problem+json"
    bad = client.post("/v1/runs", json={**body, "max_pages_per_site": 99}, headers=H)
    assert bad.status_code == 422 and "max_pages_per_site" in bad.json()["detail"]
    assert client.get("/v1/runs/nope", headers=H).status_code == 404


def test_suppression_endpoint(api, tmp_path: Path) -> None:
    client, _, _ = api
    assert client.post("/v1/suppressions", json={"value": "Info@Acme.de"}, headers=H).status_code == 204
    assert ControlStore(tmp_path / "control.sqlite").suppressed() == {"info@acme.de"}


def test_export_conflict_while_running(tmp_path: Path) -> None:
    client = TestClient(create_app(Settings(data_dir=tmp_path, api_keys=KEY), enqueue=lambda _c: None))
    rid = client.post("/v1/runs", json={"name": "queued only", "crawl": False}, headers=H).json()["run_id"]
    assert client.get(f"/v1/runs/{rid}/export", headers=H).status_code == 409


def test_health_and_metrics(api) -> None:
    client, _, _ = api
    assert client.get("/healthz").json() == {"status": "ok"}
    client.get("/v1/runs/x", headers=H)
    assert "http_request_duration_seconds" in client.get("/metrics").text
