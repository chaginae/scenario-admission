import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scenario_admission.app import create_app
from scenario_admission.client import main as client_main
from scenario_admission.config import load_settings

ROOT = Path(__file__).parents[1]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("APP_SQLITE", str(tmp_path / "reports.db"))
    monkeypatch.setenv("APP_CONFIG_DIR", str(ROOT / "configs"))
    monkeypatch.delenv("APP_OTEL_ENDPOINT", raising=False)
    return TestClient(create_app(load_settings()))


def test_stats_counts_requests_and_exposes_version(client: TestClient):
    assert client.get("/health").status_code == 200
    assert client.get("/health").status_code == 200
    body = client.get("/stats").json()
    assert body["version"] == "0.1.0"
    assert body["service"] == "scenario-admission"
    assert body["started_at"]
    # Сам вызов /stats дописывается в счётчик уже после ответа.
    assert body["requests"]["total"] == 2
    assert body["requests"]["by_status"]["200"] == 2


def test_validate_and_read_report(client: TestClient):
    document = json.loads((ROOT / "examples" / "linear-ok.json").read_text(encoding="utf-8"))
    response = client.post("/v1/scenarios/validate", json=document)
    assert response.status_code == 200
    body = response.json()
    assert body["reports"]["method"]["violations"] == []
    stored = client.get(f"/v1/reports/{body['report_id']}")
    assert stored.status_code == 200
    assert stored.json()["scenario"] == "linear-ok"


def test_bad_mode_is_400(client: TestClient):
    response = client.post("/v1/scenarios/validate?mode=nope", json={})
    assert response.status_code == 400


def test_metrics_expose_request_counter(client: TestClient):
    client.get("/stats")
    payload = client.get("/metrics").text
    assert "admission_requests_total" in payload
    assert "admission_violations_total" in payload


def test_client_commands(capsys, monkeypatch):
    monkeypatch.setattr(
        "scenario_admission.client.fetch_stats",
        lambda base: {"version": "0.1.0", "requests": {"total": 3, "by_status": {"200": 3}}},
    )
    assert client_main(["stats"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["requests"]["total"] == 3

    monkeypatch.setattr(
        "scenario_admission.client.validate_file",
        lambda base, path, mode: {"reports": {"method": {"violations": [{"class_id": 5}]}}},
    )
    assert client_main(["validate", "scenario.json"]) == 2
