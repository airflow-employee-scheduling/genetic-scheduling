"""FastAPI worker — REST endpoint for the Airflow REST DAG.

Demonstrates the (b) implementation required by Wariant A: Airflow sends an
HTTP POST per experiment to this worker, which runs the same GA in-process
and returns the result as JSON.

Endpoints:
- GET  /health           → liveness probe
- POST /run-experiment   → execute one GA experiment
"""
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.config_loader import load_scenario
from app.experiment_runner import run_experiment
from app.models import ExperimentConfig

CONFIGS_DIR = Path(__file__).resolve().parents[1] / "configs"


class RunExperimentRequest(BaseModel):
    """Schema for POST /run-experiment.

    ``scenario_file`` is a filename relative to ``configs/`` (e.g. ``default_scenario.json``).
    The worker loads it from the shared volume mount.
    """
    experiment_id: str = Field(..., min_length=1)
    scenario_file: str = Field(..., min_length=1)
    population_size: int = Field(..., gt=0)
    generations: int = Field(..., ge=0)
    mutation_rate: float = Field(..., ge=0.0, le=1.0)
    crossover_rate: float = Field(..., ge=0.0, le=1.0)
    tournament_size: int = Field(..., gt=0)
    elitism_count: int = Field(..., ge=0)
    seed: int


class RunExperimentResponse(BaseModel):
    csv_row: dict[str, Any]
    best_schedule_json: Optional[dict[str, list[str]]]
    history: list[float]


app = FastAPI(title="Employee Scheduling Worker", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/run-experiment", response_model=RunExperimentResponse)
def run_experiment_endpoint(request: RunExperimentRequest) -> RunExperimentResponse:
    scenario_path = CONFIGS_DIR / request.scenario_file
    if not scenario_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Scenario file not found: {request.scenario_file}",
        )

    scenario = load_scenario(scenario_path)
    config = ExperimentConfig(
        experiment_id=request.experiment_id,
        scenario_name=scenario.name,
        population_size=request.population_size,
        generations=request.generations,
        mutation_rate=request.mutation_rate,
        crossover_rate=request.crossover_rate,
        tournament_size=request.tournament_size,
        elitism_count=request.elitism_count,
        seed=request.seed,
    )

    result = run_experiment(config, scenario, implementation="REST")
    # "REST" — akronim pisany wielkimi literami (spójne z legendami wykresów).
    return RunExperimentResponse(
        csv_row=result.to_csv_row(),
        best_schedule_json=result.best_schedule_as_json_dict(),
        history=result.history,
    )
