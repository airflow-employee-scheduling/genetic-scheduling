"""Worker FastAPI: endpoint REST dla DAG-a REST w Airflow.

Airflow wysyla jeden HTTP POST na eksperyment do tego workera, ktory uruchamia ten sam algorytm
genetyczny i zwraca wynik jako JSON.

Endpointy:
- GET  /health          sonda zywotnosci,
- POST /run-experiment  uruchomienie jednego eksperymentu GA.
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
    """Schemat zadania POST /run-experiment.

    Pole scenario_file to nazwa pliku wzgledem katalogu configs/
    (np. default_scenario.json). Worker wczytuje go ze wspoldzielonego wolumenu.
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
    """Schemat odpowiedzi: wiersz CSV, najlepszy grafik w JSON i historia kary."""
    csv_row: dict[str, Any]
    best_schedule_json: Optional[dict[str, list[str]]]
    history: list[float]


app = FastAPI(title="Employee Scheduling Worker", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    """Sonda zywotnosci, zwraca staly status ok."""
    return {"status": "ok"}


@app.post("/run-experiment", response_model=RunExperimentResponse)
def run_experiment_endpoint(request: RunExperimentRequest) -> RunExperimentResponse:
    """Uruchamia jeden eksperyment GA dla wskazanego scenariusza.

    Zwraca 404, gdy plik scenariusza nie istnieje. W przeciwnym razie wykonuje
    algorytm i zwraca wynik jako RunExperimentResponse.
    """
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
    return RunExperimentResponse(
        csv_row=result.to_csv_row(),
        best_schedule_json=result.best_schedule_as_json_dict(),
        history=result.history,
    )
