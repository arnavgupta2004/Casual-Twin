"""HTTP API contract tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


def test_health(client) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok"


def test_docs_and_openapi_are_served(client) -> None:
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    for path in ("/health", "/api/v1/simulator/scenarios", "/api/v1/simulator/generate",
                 "/api/v1/simulator/intervene", "/api/v1/simulator/compare"):
        assert path in paths


def test_scenarios_endpoint(client) -> None:
    body = client.get("/api/v1/simulator/scenarios").json()
    assert {s["name"] for s in body["scenarios"]} == {
        "NORMAL_OPERATION", "COOLING_BLOCKAGE", "PUMP_DEGRADATION", "BEARING_WEAR", "OVERLOAD_CONDITION"}
    assert body["risk_horizon_minutes"] == 60
    assert any(v["name"] == "coolant_command" and v["actionable"] for v in body["variables"])


def test_generate_is_deterministic_and_returns_rows(client) -> None:
    payload = {"scenarios": ["BEARING_WEAR"], "n_episodes_per_scenario": 2, "n_steps": 50, "seed": 4}
    a = client.post("/api/v1/simulator/generate", json=payload).json()
    b = client.post("/api/v1/simulator/generate", json=payload).json()
    assert a["n_rows"] == 100 and len(a["telemetry"]) == 100
    assert a["telemetry"] == b["telemetry"]


def test_intervene_endpoint(client) -> None:
    payload = {"scenario": "COOLING_BLOCKAGE",
               "interventions": [{"variable": "blockage_index", "value": 0.03, "start_step": 360}],
               "n_episodes": 4, "seed": 1, "include_telemetry": True}
    body = client.post("/api/v1/simulator/intervene", json=payload).json()
    assert body["window_mean_risk"]["absolute_risk_reduction"] > 0
    assert body["interventions"][0]["notation"].startswith("do(blockage_index = 0.03)")
    assert len(body["baseline_telemetry"]) == len(body["intervened_telemetry"]) == 4 * 720
    assert body["evaluation_window"] == [360, 720]


def test_compare_endpoint(client) -> None:
    payload = {"scenario": "OVERLOAD_CONDITION", "n_episodes": 6, "seed": 2, "candidates": [
        {"label": "more cooling", "interventions": [{"variable": "coolant_command", "value": 0.9, "start_step": 360}]},
        {"label": "reduce load", "interventions": [{"variable": "operating_load", "value": 0.65, "start_step": 360}]},
    ]}
    body = client.post("/api/v1/simulator/compare", json=payload).json()
    assert [r["label"] for r in body["ranking"]] == ["reduce load", "more cooling"]


@pytest.mark.parametrize(
    ("payload", "status"),
    [
        ({"scenario": "NORMAL_OPERATION", "interventions": [{"variable": "failure_risk", "value": 0}]}, 422),
        ({"scenario": "NORMAL_OPERATION", "interventions": [{"variable": "coolant_command", "value": 3}]}, 422),
        ({"scenario": "NOT_A_SCENARIO", "interventions": [{"variable": "coolant_command", "value": 0.5}]}, 422),
        ({"scenario": "NORMAL_OPERATION", "interventions": []}, 422),
        ({"scenario": "NORMAL_OPERATION", "n_episodes": 100000,
          "interventions": [{"variable": "coolant_command", "value": 0.5}]}, 413),
    ],
)
def test_intervene_rejects_invalid_requests(client, payload, status) -> None:
    response = client.post("/api/v1/simulator/intervene", json=payload)
    assert response.status_code == status
    assert "detail" in response.json()
