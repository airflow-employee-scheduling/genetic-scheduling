"""Smoke testy dla workera FastAPI. Używa TestClient FastAPI — bez prawdziwego HTTP."""
import pytest

try:
    from fastapi.testclient import TestClient
except ImportError:
    pytest.skip("fastapi nie jest zainstalowane lokalnie", allow_module_level=True)

from app.api_worker import app

client = TestClient(app)


def test_health_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_run_experiment_returns_csv_row_and_schedule():
    response = client.post(
        "/run-experiment",
        json={
            "experiment_id": "api-test-1",
            "scenario_file": "default_scenario.json",
            "population_size": 8,
            "generations": 4,
            "mutation_rate": 0.1,
            "crossover_rate": 0.7,
            "tournament_size": 3,
            "elitism_count": 1,
            "seed": 7,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["csv_row"]["implementacja"] == "REST"
    assert body["csv_row"]["status"] == "sukces"
    assert body["best_schedule_json"] is not None
    assert isinstance(body["history"], list)


def test_run_experiment_404_for_missing_scenario():
    response = client.post(
        "/run-experiment",
        json={
            "experiment_id": "api-test-2",
            "scenario_file": "does_not_exist.json",
            "population_size": 4,
            "generations": 2,
            "mutation_rate": 0.1,
            "crossover_rate": 0.7,
            "tournament_size": 2,
            "elitism_count": 1,
            "seed": 1,
        },
    )
    assert response.status_code == 404
